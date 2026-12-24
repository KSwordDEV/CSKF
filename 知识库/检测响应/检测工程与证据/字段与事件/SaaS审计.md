# SaaS 平台审计（Salesforce、Atlassian、Snowflake）

适用系统与版本：Salesforce Enterprise/Unlimited（EventLogFile、REST/SOAP API）、Atlassian Cloud（Jira/Confluence 审计记录 API，端点与字段按订阅核对）、Snowflake（`SNOWFLAKE.ACCOUNT_USAGE` 视图，SnowSQL 1.x / Snowflake CLI `snow`）；以现场版本与许可为准 ｜ 权限与前提：只读审计权限（Salesforce `View Event Log Files`/API 启用、Atlassian 审计读取权限、Snowflake `ACCOUNT_USAGE` 对应角色如 `ACCOUNTADMIN`/`SECURITYADMIN` 或只读自定义角色）；日志导出与留存受许可与订阅影响；本卡只读，不修改用户权限、共享设置、集成应用或导出配置 ｜ 完整命令：见下节，覆盖 Salesforce EventLogFile 查询、Atlassian 审计记录 API 读取、Snowflake 登录/查询/权限视图只读查询与字段对齐 ｜ 预期输出或字段样例：Salesforce `EventLogFile` 的 `EventType`/`LogDate`/`LogFileLength`/`LogFile` 与 CSV 内 `EVENT_TYPE`/`USER_ID`/`CLIENT_IP`；Atlassian 审计记录 `id`/`time`/`action`/`actor`/`target`/`category`；Snowflake `LOGIN_HISTORY`/`QUERY_HISTORY`/`ACCESS_HISTORY` 的 `EVENT_TIMESTAMP`/`USER_NAME`/`CLIENT_IP`/`IS_SUCCESS`/`QUERY_TYPE`/`ROWS_PRODUCED` ｜ 失败或空结果判据：`INVALID_SESSION_ID`/权限不足表示认证或对象权限问题；`EventLogFile` 仅保留有限天数（按版本核对）、Snowflake `ACCOUNT_USAGE` 有小时级延迟；API 端点或字段名与订阅不符时以厂商当前文档与样本核对，空结果不等于无活动 ｜ 对应事件与日志字段：Salesforce `<LOG_PATH>`（EventLogFile 导出 CSV/JSON）、Atlassian `<LOG_PATH>`（审计 API 响应）、Snowflake `<LOG_PATH>`（视图导出）；字段 `EventType`、`USER_ID`、`CLIENT_IP`、`action`、`actor`、`category`、`EVENT_TIMESTAMP`、`USER_NAME`、`AUTHENTICATION_METHOD`、`IS_SUCCESS`、`QUERY_TYPE`、`BYTES_SCANNED`、`ROWS_PRODUCED`、`OBJECTS_MODIFIED`；事件类型与 ID 写卡时核对 ｜ 来源与许可：Salesforce Event Log Files 与 REST API 文档、Atlassian Cloud Audit Log API 文档、Snowflake `ACCOUNT_USAGE` 视图文档、MITRE ATT&CK T1078.004、T1098、T1048（Exfiltration）；库内自写 MIT；取得 2026-12-24；仅用于授权租户只读查询 ｜ 证据状态：文档核对

## 适用系统与版本

- 三个 SaaS 的审计能力差异较大，跨源检测前先明确数据源、延迟与留存：
  - Salesforce：`EventLogFile` 对象保存按天/按小时生成的压缩 CSV 日志，涵盖登录、API 调用、报表导出、权限与共享变更、Apex/集成事件；可查询元数据（`EventType`、`LogDate`、`LogFileLength`、`LogFile` 链接），下载解析需相应权限，日志保留天数依版本与许可核对。
  - Atlassian Cloud：Jira/Confluence 审计记录覆盖登录、权限与组变更、应用授权、导出与管理员操作；REST 端点、字段与留存随产品与订阅变化，写卡时核对 `/rest/api/3/auditing/record` 等端点是否适用于当前站点。
  - Snowflake：`SNOWFLAKE.ACCOUNT_USAGE` 提供 `LOGIN_HISTORY`、`QUERY_HISTORY`、`ACCESS_HISTORY`（版本/版本许可要求）、`GRANTS_TO_ROLES`、`USERS`、`API_AUTHENTICATION_HISTORY` 等视图；`ACCESS_HISTORY` 需相应版本与权限，视图数据存在小时级延迟，留存按文档核对。
- 本卡作为字段与事件参考，统一给出「登录、权限、导出、集成/令牌」四类观测字段与规则方向；与 B-AUDIT-13（Entra ID）、B-AUDIT-14（M365）、B-AUDIT-15（Okta）按主体、IP 与时间窗对齐。

## 权限与前提

- 只读权限：Salesforce 需 `View Event Log Files` 与 API 访问；Atlassian 需审计日志读取或站点管理员只读权限；Snowflake 需对 `ACCOUNT_USAGE` 视图的 `SELECT` 权限（部分视图仅 `ACCOUNTADMIN` 可见）。
- 令牌/会话仅从环境变量读取（如 `$env:SALESFORCE_TOKEN`、`$env:ATLASSIAN_TOKEN`），不打印、不落盘、不写入正式文档；不调用任何 `POST`/`PATCH`/`DELETE` 写接口。
- 导出日志可能含真实用户名、IP、查询文本与对象名，按授权范围保存到离线受控位置；正式文档只保留字段名、合成值与占位符。
- 占位符 `<SF_INSTANCE>`、`<ATLASSIAN_DOMAIN>`、`<AUDIT_API_PATH>`、`<SNOWFLAKE_ACCOUNT>`、`<USER>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>` 按现场替换。

## 完整命令

```powershell
# 1) Salesforce：只读查询 EventLogFile 元数据（SOQL 经 REST API，令牌来自环境变量）
$sf = "https://<SF_INSTANCE>.salesforce.com/services/data/v59.0/query?q=" +
  [uri]::EscapeDataString("SELECT Id, EventType, LogDate, LogFileLength, Interval FROM EventLogFile WHERE LogDate >= <START_DATE> ORDER BY LogDate DESC LIMIT 50")
$sfHeaders = @{ Authorization = "Bearer $env:SALESFORCE_TOKEN"; Accept = 'application/json' }
$sfRes = Invoke-RestMethod -Uri $sf -Headers $sfHeaders -Method Get -ErrorAction Stop
$sfRes.records | Select-Object Id, EventType, LogDate, LogFileLength, Interval | Format-Table -AutoSize
$sfRes.records | Group-Object EventType | Sort-Object Count -Descending | Select-Object Count, Name

# 2) Atlassian：只读读取审计记录（端点与查询参数按站点文档核对）
$at = "https://<ATLASSIAN_DOMAIN><AUDIT_API_PATH>?from=<START_TIME>&to=<END_TIME>&limit=100"
$atHeaders = @{ Authorization = "Bearer $env:ATLASSIAN_TOKEN"; Accept = 'application/json' }
$atRes = Invoke-RestMethod -Uri $at -Headers $atHeaders -Method Get -ErrorAction Stop
$atRes.records | Select-Object id, time, action, category, @{n='Actor';e={$_.actor.displayName}}, @{n='Target';e={$_.target.name}} | Format-Table -Wrap
```

```bash
# 3) Snowflake：只读查询 ACCOUNT_USAGE 视图（使用既有授权会话，不输出真实查询文本）
snowsql -a <SNOWFLAKE_ACCOUNT> -q "SELECT EVENT_TIMESTAMP, USER_NAME, CLIENT_IP, IS_SUCCESS, LOGIN_TYPE, AUTHENTICATION_METHOD, ERROR_MESSAGE FROM SNOWFLAKE.ACCOUNT_USAGE.LOGIN_HISTORY WHERE EVENT_TIMESTAMP >= '<START_TIME>' ORDER BY EVENT_TIMESTAMP DESC LIMIT 50;" 2>/dev/null
snowsql -a <SNOWFLAKE_ACCOUNT> -q "SELECT START_TIME, USER_NAME, ROLE_NAME, QUERY_TYPE, EXECUTION_STATUS, ROWS_PRODUCED, BYTES_SCANNED, WAREHOUSE_NAME FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY WHERE START_TIME >= '<START_TIME>' ORDER BY START_TIME DESC LIMIT 50;" 2>/dev/null
snowsql -a <SNOWFLAKE_ACCOUNT> -q "SELECT EVENT_TIMESTAMP, USER_NAME, ROLE_NAME, OPERATION, OBJECT_NAME, OBJECT_TYPE FROM SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_ROLES WHERE CREATED_ON >= '<START_TIME>' ORDER BY CREATED_ON DESC LIMIT 50;" 2>/dev/null
# 如已授权且有相应版本：ACCESS_HISTORY 观察对象访问与列级访问（字段名写卡时核对）
snowsql -a <SNOWFLAKE_ACCOUNT> -q "SELECT USER_NAME, QUERY_ID, DIRECT_ACCESS_FROM_ROLE_ID, OBJECTS_MODIFIED FROM SNOWFLAKE.ACCOUNT_USAGE.ACCESS_HISTORY LIMIT 20;" 2>/dev/null

# 4) 离线导出日志：按事件类型/操作与主体聚合，识别导出与权限变更异常
jq -r '.records[] | [.LogDate, .EventType, .LogFileLength] | @tsv' <LOG_PATH> 2>/dev/null | head -40
jq -r '.records[] | [.time, .action, (.actor.displayName // "-"), (.category // "-")] | @tsv' <LOG_PATH> 2>/dev/null | sort | uniq -c | sort -rn | head -30
```

参数就地说明：Salesforce 查询 `EventLogFile` 元数据（`LogDate >= <START_DATE>`、`ORDER BY`、`LIMIT`）避免直接下载日志内容；Atlassian 以 `from`/`to`/`limit` 拉取审计记录；`snowsql -a -q` 只读查询 `ACCOUNT_USAGE` 视图；`jq` 对离线副本按事件类型/操作聚合。API 版本号（示例 v59.0）、端点与视图字段按现场版本核对。

## 预期输出或字段样例

- Salesforce `EventLogFile` 元数据合成样例：

```text
Id              EventType        LogDate      LogFileLength
<RANGE_ID>      Login            2026-12-24   20480
<RANGE_ID>      API              2026-12-24   8192
<RANGE_ID>      ReportExport     2026-12-24   1024
```

CSV 内常见字段：`EVENT_TYPE`、`USER_ID`、`USER_NAME`、`CLIENT_IP`、`LOGIN_STATUS`、`REQUEST_ID`、`OBJECT_ID`、`API_VERSION`、`ENTITLEMENT_NAME`；判读关注异常 `Login` 失败/成功序列、罕见 `ReportExport`/`BulkApi` 与权限/共享变更事件。
- Atlassian 审计记录合成样例（JSON 字段节选）：

```json
{"id":"<AUDIT_ID>","time":"2026-12-24T08:15:00Z","action":"Group membership added","category":"group management","actor":{"displayName":"<USER>"},"target":{"name":"<GROUP>"},"location":"<ATLASSIAN_DOMAIN>"}
```

- Snowflake `LOGIN_HISTORY` 合成样例：`EVENT_TIMESTAMP=2026-12-24T08:20:00Z`、`USER_NAME=<USER>`、`CLIENT_IP=198.51.100.60`、`IS_SUCCESS=YES`、`AUTHENTICATION_METHOD=PASSWORD`、`LOGIN_TYPE=SNOWSQL`；`QUERY_HISTORY` 关注 `QUERY_TYPE`（`SELECT`/`COPY INTO`/`CREATE`/`GRANT`）、`ROWS_PRODUCED`、`BYTES_SCANNED` 与异常 `EXECUTION_STATUS`。

## 失败或空结果判据

- Salesforce `INVALID_SESSION_ID`/` insufficient access rights on object id`：令牌过期或缺少 `View Event Log Files`/API 权限；按授权重新获取只读会话，不以空输出判为无事件。
- Salesforce `EventLogFile` 查询结果为空：`LogDate` 过滤超出保留窗口（天数随版本/许可核对）或事件按小时/天聚合尚未生成；调整时间窗并按 `Interval` 核对。
- Atlassian `401`/`403` 或端点 404：令牌权限不足或审计 API 路径与产品/订阅不匹配；按站点当前文档核对 `<AUDIT_API_PATH>` 与字段。
- Snowflake `SQL access control error`/对象不存在：角色无权访问 `ACCOUNT_USAGE` 视图或版本不支持 `ACCESS_HISTORY`；申请只读角色并核对版本。
- Snowflake 视图延迟：数据存在小时级滞后，刚发生的操作未出现不代表未执行；按时间窗回看核对。
- 离线日志为空或字段缺失：导出/采集链路未配置或日志格式与预期不同，先抽样查看原始记录结构再写规则。

## 对应事件与日志字段

- Salesforce EventLogFile（CSV 字段按 `EventType` 变化）：`EVENT_TYPE`、`USER_ID`、`USER_NAME`、`CLIENT_IP`、`LOGIN_STATUS`、`LOGIN_TYPE`、`REQUEST_ID`、`TIMESTAMP`、`INSTANCE_URL`、`API_VERSION`、`OBJECT_ID`、`ENTITY_DEFINITION_ID`、`ENTITLEMENT_NAME`、`RUN_TIME`、`STATUS`；常见类别 `Login`、`Logout`、`API`、`BulkApi`、`ReportExport`、`ApexCallout`、`Sharing`、`PermissionSetAssignment`/`ObjectManagement` 相关（具体枚举写卡时核对）。日志位置 `<LOG_PATH>`。
- Atlassian Cloud 审计记录：`id`、`time`、`action`、`category`、`actor`（`accountId`/`displayName`/`email`）、`target`、`location`、`attributes`、`authorisation`、`eventSource`；关注登录、MFA、API 令牌、应用授权、组/权限变更、导出类 `action` 字符串（以站点样本核对）。日志位置 `<LOG_PATH>`。
- Snowflake `ACCOUNT_USAGE`：`LOGIN_HISTORY`（`EVENT_TIMESTAMP`、`USER_NAME`、`CLIENT_IP`、`IS_SUCCESS`、`LOGIN_TYPE`、`AUTHENTICATION_METHOD`、`ERROR_MESSAGE`、`CLIENT_DRIVER`）、`QUERY_HISTORY`（`QUERY_ID`、`START_TIME`、`END_TIME`、`USER_NAME`、`ROLE_NAME`、`QUERY_TYPE`、`QUERY_TEXT`、`EXECUTION_STATUS`、`ROWS_PRODUCED`、`BYTES_SCANNED`、`WAREHOUSE_NAME`）、`ACCESS_HISTORY`（`USER_NAME`、`QUERY_ID`、`OBJECTS_MODIFIED`、`DIRECT_ACCESS_FROM_ROLE_ID`、`BASE_OBJECTS_ACCESSED`、`COLUMNS_ACCESSED`，可用版本核对）、`GRANTS_TO_ROLES`（`CREATED_ON`、`GRANTEE_NAME`、`ROLE_NAME`、`PRIVILEGE`、`OBJECT_NAME`）、`USERS`、`API_AUTHENTICATION_HISTORY`。日志位置 `<LOG_PATH>`。
- 关联键：`USER_NAME`/`USER_ID`/`actor.accountId`、来源 IP、时间窗与请求/查询 ID；跨源主体与时区对齐见 [跨源对齐](跨源对齐.md)、[云审计日志](云审计日志.md) 与 [事件缺失判据](事件缺失判据.md)。

## 检测规则方向与误报对照

- 规则方向：
  - 登录与令牌：异常 IP/地理位置或失败后成功登录；Salesforce 集成用户/API 令牌高频调用、Atlassian API 令牌新建与异常来源、Snowflake `LOGIN_HISTORY` 中非常用 `CLIENT_IP`/`AUTHENTICATION_METHOD` 或 `IS_SUCCESS=NO` 突增。
  - 权限变更：Salesforce 权限集/共享规则变更、Atlassian 组与管理员角色变更、Snowflake `GRANTS_TO_ROLES` 出现高权限授予或 `ACCOUNTADMIN`/`SECURITYADMIN` 角色分配。
  - 导出与批量读取：Salesforce `ReportExport`/`BulkApi` 异常增量、Atlassian 导出/附件下载类审计动作、Snowflake 大 `ROWS_PRODUCED`/`BYTES_SCANNED` 的 `SELECT`/`COPY INTO` 与 `ACCESS_HISTORY` 中敏感对象访问。
  - 集成与自动化：新增连接应用/OAuth 授权、集成用户来源 IP 切换、短时间跨三平台同一主体的异常操作链。
  - 留存与缺口：按天统计各平台事件量与最早/最晚时间，连续空白或显著低于基线时核对导出链路与留存策略。
- 误报来源：日报/月度报表定时导出、ETL 与 BI 工具的批量 `SELECT`、合法管理员权限审批变更、SSO 与代理导致的 IP 变化、SaaS 厂商维护或服务账号自动化。
- 调优：按「主体 × 客户端/API 令牌 × 来源 IP × 时段」建基线，区分人工与自动化主体；对导出/查询设置按角色与对象分级的阈值，而非全量告警；Snowflake 查询评估需结合 `QUERY_TEXT` 之外的 `QUERY_TYPE`/扫描量并脱敏；所有 API 端点、事件枚举与视图字段上线前在目标订阅抽样核对。

## 来源与许可

- 来源：Salesforce Event Log Files 与 REST API 文档（<https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/>）；Atlassian Cloud Audit Log 与 REST API 文档（<https://developer.atlassian.com/cloud/>）；Snowflake `ACCOUNT_USAGE` 视图参考（<https://docs.snowflake.com/en/sql-reference/account-usage>）；MITRE ATT&CK T1078.004、T1098、T1048（<https://attack.mitre.org/>）。
- 版本：按 2024–2026 年公开文档整理；Salesforce API 版本、Atlassian 站点端点与 Snowflake 视图可用性随许可与订阅变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读查询命令，MIT 许可；厂商文档按各自发布者许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名，未复制原文。
- 适用条件：仅用于已授权 SaaS 租户只读审计；令牌仅从环境变量读取，不输出真实用户、查询文本、对象名或生产日志明文，不修改权限、集成应用或导出配置。

## 证据状态

文档核对。命令、字段与检测方向依据厂商官方文档整理，未在真实 Salesforce/Atlassian/Snowflake 租户或靶场执行，示例为合成值；写自动规则前需在目标订阅核对 API 端点、事件枚举、视图可用性与留存窗口。
