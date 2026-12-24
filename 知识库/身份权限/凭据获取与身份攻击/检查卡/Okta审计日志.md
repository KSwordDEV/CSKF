# Okta 审计日志检测

适用系统与版本：Okta Workforce Identity Cloud（System Log API `/api/v1/logs`、Log Streaming 到 SIEM；API 版本以租户文档为准） ｜ 权限与前提：只读 API 令牌或 Okta 管理员只读角色（如 `ReadOnlyAdmin`/`OrgReadOnly`，令牌存于环境变量，不写入文档）；需已启用 System Log 采集与导出；本卡只读，不创建/吊销 API 令牌、不修改 MFA/应用/组策略 ｜ 完整命令：见下节，覆盖 System Log API 分页拉取、登录/MFA/应用授权/管理员变更/API 令牌事件筛选、事件类型与结果聚合、留存与缺口核对 ｜ 预期输出或字段样例：`eventId`、`eventType`、`eventTime`、`severity`、`actor.alternateId`、`target`、`client.ipAddress`、`client.userAgent`、`outcome.result`、`outcome.reason`、`request.id`、`transaction.id`、`displayMessage` ｜ 失败或空结果判据：`401 Unauthorized`/`403 Forbidden` 表示令牌无效或权限不足；`429 Too Many Requests` 需退避；无返回记录时先核对 `since`/`until` 时间窗、时区与留存期，空结果不等于无活动 ｜ 对应事件与日志字段：Okta System Log（`<LOG_PATH>` 或 SIEM 中对应索引）；`eventType` 前缀 `user.session.*`、`user.authentication.*`、`user.account.*`、`group.user_membership.*`、`application.*`、`system.api_token.*`；字段 `eventId`、`eventType`、`eventTime`、`actor`、`target`、`client`、`outcome`、`authenticationContext`、`debugContext`、`transaction`、`legacyEventType`；具体事件类型名写卡时核对 ｜ 来源与许可：Okta System Log API 与事件类型参考、Okta Log Streaming 文档、MITRE ATT&CK T1078.004、T1098、T1550；库内自写 MIT；取得 2026-12-24；仅用于授权 Okta 租户只读查询 ｜ 证据状态：文档核对

## 适用系统与版本

- Okta System Log 记录认证、MFA、会话、授权、组/应用变更与 API 令牌活动；事件类型采用点分命名（如 `user.session.start`、`user.authentication.auth_via_mfa`），具体枚举与字段随 Okta 版本和订阅变化，写自动规则前按租户导出样本核对。
- 观测面：
  - 登录与 MFA：`user.session.*`、`user.authentication.*`，关注 `outcome.result`（`SUCCESS`/`FAILURE`）、`outcome.reason`、来源 IP、User-Agent、设备/因素与异常失败后成功序列。
  - 应用授权与管理员变更：`group.user_membership.*`、`user.account.privilege.grant`、`application.*`、管理员角色/权限变更类事件，关注非批准主体授予高权限或新建 OAuth 应用/授权。
  - API 令牌与会话：`system.api_token.*` 及令牌认证相关事件，关注新建长期令牌、令牌来源 IP 与正常使用基线偏离。
  - 采集与留存：System Log API 分页拉取（`Link: <...>; rel="next"`）、Log Streaming/Okta SIEM 集成与租户留存策略；留存时长随订阅与配置不同，写卡时核对。
- 与 B-AUDIT-13（Entra ID）、B-AUDIT-16（SAML）、B-AUDIT-19（SaaS 审计）按主体与时间窗对齐，避免跨身份源重复判定。

## 权限与前提

- 只读 API 令牌通过环境变量传入（如 `$env:OKTA_API_TOKEN`），不打印、不落盘、不写入正式卡；令牌权限按最小授权申请。
- 请求仅调用 `GET /api/v1/logs` 及只读筛选；不调用创建/吊销令牌、停用用户或更新应用配置的 API。
- 分页拉取需处理速率限制与 `Link` .next 链接；输出中含真实用户标识与 IP，按授权范围保存，不写入正式文档。
- 占位符 `<OKTA_DOMAIN>`、`<USER>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`、`<EVENT_TYPE>` 按现场替换；示例 IP 仅用 RFC 5737 文档网段。

## 完整命令

```powershell
# 1) 从环境变量读取只读 API 令牌（不打印令牌），按时间窗与事件前缀拉取 System Log
$domain = '<OKTA_DOMAIN>'
$since = '<START_TIME>'   # ISO 8601，例如 2026-12-24T00:00:00Z
$until = '<END_TIME>'
$headers = @{ Authorization = "SSWS $env:OKTA_API_TOKEN"; Accept = 'application/json' }

# 首次请求：filter 使用 eventType 前缀，limit 控制单页条数
$uri = "https://$domain/api/v1/logs?since=$since&until=$until&limit=100&filter=`"eventType sw `"`"user.session`"`"`""
$page = Invoke-RestMethod -Uri $uri -Headers $headers -Method Get -ErrorAction Stop
$all = @($page)
# 按 Link 头的 rel="next" 继续只读分页（最多 10 页作为抽样上限，按需调整）
for ($i = 0; $i -lt 10 -and $page.Count -gt 0; $i++) {
  $resp = Invoke-WebRequest -Uri $uri -Headers $headers -Method Get -UseBasicParsing -ErrorAction Stop
  $next = ($resp.Headers['Link'] -split ',') | Where-Object { $_ -match 'rel="next"' } | Select-Object -First 1
  if (-not $next) { break }
  $uri = ($next -replace '.*<([^>]+)>.*', '$1')
  $page = Invoke-RestMethod -Uri $uri -Headers $headers -Method Get -ErrorAction Stop
  $all += $page
}

# 2) 字段抽取与按事件类型/结果聚合（不输出 displayMessage 中的敏感上下文全文）
$all | Select-Object eventId, eventType, eventTime, severity,
  @{n='Actor';e={$_.actor.alternateId}}, @{n='ClientIP';e={$_.client.ipAddress}},
  @{n='Result';e={$_.outcome.result}}, @{n='Reason';e={$_.outcome.reason}},
  @{n='Transaction';e={$_.transaction.id}} | Format-Table -Wrap
$all | Group-Object eventType, outcome.result | Sort-Object Count -Descending | Select-Object -First 30 Count, Name

# 3) 关注事件筛选：MFA、组/管理员权限、API 令牌与应用授权（前缀写卡时核对）
$watch = 'user.authentication','user.account.privilege','group.user_membership','application.','system.api_token'
$all | Where-Object { $w = $_.eventType; $watch | Where-Object { $w -like "$_*" } } |
  Select-Object eventTime, eventType, severity, @{n='Actor';e={$_.actor.alternateId}},
                @{n='Target';e={($_.target | ForEach-Object { $_.alternateId }) -join ','}},
                @{n='Result';e={$_.outcome.result}}, @{n='ClientIP';e={$_.client.ipAddress}} |
  Format-Table -Wrap
```

```bash
# 4) 离线 System Log 导出副本：按事件类型与结果聚合（只读）
jq -r '[.eventTime, .eventType, (.actor.alternateId // "-"), (.client.ipAddress // "-"), (.outcome.result // "-")] | @tsv' <LOG_PATH> 2>/dev/null | head -40
jq -r '.eventType' <LOG_PATH> 2>/dev/null | sort | uniq -c | sort -rn | head -40
```

参数就地说明：`Invoke-RestMethod -Uri -Headers -Method Get` 只读调用 System Log API，`SSWS $env:OKTA_API_TOKEN` 从环境变量取令牌；`since`/`until`/`limit`/`filter` 限定时间窗与事件前缀，`sw` 为 startswith 过滤；`Link` 头 `rel="next"` 用于分页；PowerShell 的 `Group-Object` 与 `jq` 仅做字段抽取与聚合，不修改数据。具体过滤语法与速率限制以租户 API 文档核对。

## 预期输出或字段样例

- System Log 单条合成样例（JSON 字段节选）：

```json
{"eventId":"<EVENT_ID>","eventType":"user.session.start","eventTime":"2026-12-24T08:00:00Z","severity":"INFO","actor":{"id":"<ACTOR_ID>","alternateId":"<USER>","displayName":"<ACTOR_NAME>"},"client":{"ipAddress":"198.51.100.40","userAgent":{"rawUserAgent":"<UA>"}},"outcome":{"result":"SUCCESS","reason":"null"},"transaction":{"id":"<TRANSACTION_ID>"},"request":{"id":"<REQUEST_ID>"}}
```

- 聚合样例（合成）：`user.session.start FAILURE` 计数在某来源 IP 短时间突增随后 `user.authentication.auth_via_mfa SUCCESS`，应结合同一 `transaction.id`/主体核查是否为密码猜测后 MFA 通过或合法重试。
- 管理员与令牌变更样例：`user.account.privilege.grant`、`group.user_membership.add`、`system.api_token.create`（事件名以租户核对）中 `actor.alternateId` 非批准管理员或 `client.ipAddress` 非常用网段，进入核查。
- 留存核对：计算导出窗口内最早/最晚 `eventTime` 与请求时间差，若可用历史明显短于策略预期，记录为采集/留存缺口。

## 失败或空结果判据

- `401 Unauthorized`：API 令牌无效或已过期；`403 Forbidden`：令牌权限或管理员角色不足；按授权重新签发只读令牌，不以空输出判断无事件。
- `429 Too Many Requests`：触发速率限制，需按响应头退避后重试，避免高频全量拉取。
- 返回空数组：时间窗超出留存范围、`since`/`until` 格式或时区错误、filter 语法不匹配实际 `eventType`；先用无 filter 的短窗口抽样核对。
- `eventType` 枚举与文档不一致：Okta 事件类型随版本新增/调整，写卡时按 `<LOG_PATH>` 样本核对；本卡列出的前缀仅作检索入口。
- `debugContext`/`authenticationContext` 缺失：部分事件不填充，改用 `outcome.reason`、`legacyEventType` 与 SIEM 侧关联字段。
- 无 Log Streaming 或 SIEM 索引为空：租户未配置导出或索引映射变化；先用 System Log API 核对原始事件再排查链路。

## 对应事件与日志字段

- Okta System Log 通用字段：`eventId`、`eventType`、`eventTime`、`severity`、`displayMessage`、`actor`（`id`、`alternateId`、`displayName`、`type`）、`target`（对象数组，含 `id`/`alternateId`/`displayName`/`type`）、`client`（`ipAddress`、`userAgent.rawUserAgent`、`device`、`geographicalContext`）、`authenticationContext`（`authenticationStep`、`credentialProvider`、`externalSessionId`）、`outcome`（`result`、`reason`）、`request`（`id`、`method`、`url`）、`transaction`（`id`、`type`）、`debugContext`（`debugData`、`requestId`）、`legacyEventType`、`published`。
- 事件类别（具体类型名写卡时核对）：登录 `user.session.start`/`user.session.end`；认证与 MFA `user.authentication.*`；账户与权限 `user.account.*`、`user.account.privilege.grant`；组成员 `group.user_membership.*`；应用与授权 `application.*`；API 令牌 `system.api_token.*` 与管理员变更类事件。
- 日志位置占位：`<LOG_PATH>`（离线导出 JSON/JSONL 或 SIEM 索引）；关联键 `transaction.id`、`request.id`、`actor.alternateId`、`client.ipAddress`。

## 检测规则方向与误报对照

- 规则方向：
  - 认证异常：同一主体短时间 `FAILURE` 后 `SUCCESS`、`outcome.reason` 集中在 MFA 拒绝/密码错误、陌生 `client.ipAddress` 与 User-Agent、异常 `authenticationContext` 因素组合。
  - MFA 与会话：MFA 因素变更/重置、异常会话持续与并发登录、高权限应用访问前缺少 MFA 步骤（按租户策略核对）。
  - 权限与应用授权：非批准管理员执行 `user.account.privilege.grant`/`group.user_membership.add`；新应用或 OAuth 授权由非批准主体发起，或授予范围显著高于基线。
  - API 令牌与流水线：新增长期令牌、令牌在非常用 IP/时段调用管理类 API；与人工管理员操作时间线对比。
  - 采集完整性：按小时统计事件量与最早/最晚事件时间，出现连续空白或总量骤降时核对导出链路与留存。
- 误报来源：合法管理员日常授权与应用变更、自动化/配置管理使用 API 令牌、出差与 VPN 导致的 IP/地理变化、用户自助重置 MFA、Okta 内部服务事件与代理链导致的 IP 变化。
- 调优：按「主体角色 × 应用 × 来源 IP/ASN × 时段」建立基线；用 `transaction.id` 串联多步认证与授权事件，避免单条 `SUCCESS` 告警；维护批准 API 令牌清单与到期复核周期；规则上线前在租户导出样本上核对 `eventType` 与字段拼写。

## 来源与许可

- 来源：Okta Developer 文档，System Log API 与事件类型参考（<https://developer.okta.com/docs/reference/api/system-log/>）、Okta System Log 事件类型目录与 Log Streaming 文档（<https://help.okta.com/>）；MITRE ATT&CK T1078.004、T1098、T1550（<https://attack.mitre.org/>）。
- 版本：按 2024–2026 年公开文档整理；事件类型枚举、留存时长与速率限制随订阅与区域变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读查询命令，MIT 许可；Okta 文档按 Okta 发布者许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名，未复制原文。
- 适用条件：仅用于已授权 Okta 租户只读审计；API 令牌仅从环境变量读取，不输出真实用户、IP、令牌或生产日志内容，不修改租户配置。

## 证据状态

文档核对。命令、事件类型、字段与检测方向依据官方文档整理，未在真实 Okta 租户或靶场执行，示例为合成值；写自动规则前需在目标租户核对 `eventType` 枚举、字段结构与留存策略。
