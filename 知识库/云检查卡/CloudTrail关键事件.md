# CloudTrail 关键事件清单

适用系统与版本：AWS CloudTrail（管理事件、S3/Lambda 数据事件、CloudTrail Insights；AWS CLI v2、`jq` 1.6+、Athena/CloudWatch Logs Insights 查询；审计事件 structure `eventVersion` 1.05–1.11） ｜ 权限与前提：需 `cloudtrail:LookupEvents`、读取日志桶/CloudWatch Logs 组的只读权限，或 Athena 查询权限；只读查询，不开启/停止 Trail、不修改事件选择器、不写日志桶 ｜ 完整命令：见下节，覆盖身份/策略/密钥/角色切换与 S3 访问事件的 LookupEvents、S3 日志 `jq`、Athena 与 CloudWatch Logs Insights 查询模板 ｜ 预期输出或字段样例：`eventSource`、`eventName`、`eventTime`、`userIdentity.type/arn/accountId`、`sourceIPAddress`、`requestParameters`、`responseElements`、`errorCode`、`eventID` ｜ 失败或空结果判据：`Unable to locate credentials`/`ExpiredToken` 为未配置或会话过期；`AccessDenied` 为权限不足；`lookup-events` 仅覆盖有限窗口且空结果不等于未发生；`NoSuchKey`/无日志对象说明前缀、区域或日期错误 ｜ 对应事件与日志字段：CloudTrail 事件 JSON（`eventVersion`、`eventID`、`eventTime`、`eventSource`、`eventName`、`awsRegion`、`sourceIPAddress`、`userAgent`、`userIdentity`、`requestParameters`、`responseElements`、`errorCode`、`readOnly`、`eventCategory`、`recipientAccountId`）、日志路径 `s3://<BUCKET>/AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/<YYYY>/<MM>/<DD>/<FILE>.json.gz`、`<LOG_PATH>` ｜ 来源与许可：AWS CloudTrail User Guide/API Reference、AWS CLI v2 Command Reference、CloudTrail 事件参考；版本写卡时核对；取得 2026-12-24；库内自写 MIT，AWS 文档版权归 Amazon Web Services；仅用于授权 AWS 账户只读审计 ｜ 证据状态：文档核对

## 适用系统与版本

- 适用 AWS CloudTrail 管理事件、数据事件与 Insights；事件结构以 `eventVersion` 区分，字段随服务增加（如 `tlsDetails`、`sessionCredentialFromConsole`、`eventCategory`），本卡按常见 1.05–1.11 整理。
- `aws cloudtrail lookup-events` 仅覆盖有限历史窗口（通常 90 天内，具体以账户/区域和事件类型为准），完整历史需查 Trail 投递的 S3 日志、CloudWatch Logs 或 CloudTrail Lake/Athena 表。
- CloudTrail 默认记录管理事件；S3 对象级 `GetObject`/`PutObject`/`DeleteObject` 等需在 Trail 中选择数据事件（或使用 S3 服务器访问日志），未启用时无记录。CloudTrail Insights 记录异常 API 调用量，字段与普通事件不同，需单独查询。
- 区域说明：IAM、STS 等全局服务事件通常在 `us-east-1` 记录或按 Trail 的 `IncludeGlobalServiceEvents` 投递；查询时核对 `--region` 与 `<REGION>` 占位。

## 权限与前提

- 只读权限示例：`cloudtrail:LookupEvents`、`cloudtrail:GetTrailStatus`、`cloudtrail:DescribeTrails`、`cloudtrail:GetEventSelectors`、`s3:ListBucket`/`s3:GetObject`（审计日志桶前缀）、`logs:FilterLogEvents`/`logs:StartQuery`（若使用 CloudWatch Logs）、Athena `StartQueryExecution`/`GetQueryResults`（若使用 Athena）。
- 不得调用 `StopLogging`/`StartLogging`/`UpdateTrail`/`PutEventSelectors`/`PutInsightSelectors` 等写操作；不修改日志桶策略、不导出或修改事件。
- 占位符按现场替换：`<PROFILE>`、`<REGION>`、`<ACCOUNT_ID>`、`<BUCKET>`、`<CLOUDTRAIL_TABLE>`、`<LOG_GROUP>`、`<LOG_PATH>`、`<EVENT_ID>`、`<USER>`、`<ROLE_NAME>`、`<START_UTC>`、`<END_UTC>`。
- 云凭据通过 AWS CLI profile/环境变量/SSO 会话提供，不写入命令参数或交付文档；检索结果中的账户 ID、ARN、IP 与资源名按授权范围保存，不写入正式卡。

## 完整命令

```bash
# 0) 版本、身份与 Trail 覆盖范围
aws --version
aws sts get-caller-identity --profile <PROFILE> --region <REGION> --output json
aws cloudtrail describe-trails --profile <PROFILE> --region <REGION> --include-shadow-trails \
  --query 'trailList[*].[Name,HomeRegion,IsMultiRegionTrail,IncludeGlobalServiceEvents,LogFileValidationEnabled,S3BucketName,CloudWatchLogsLogGroupArn]' --output table
aws cloudtrail get-event-selectors --trail-name <TRAIL_NAME> --profile <PROFILE> --region <REGION> --output json

# 1) LookupEvents：按事件名/来源/身份/资源查询最近窗口（单条件示例，可循环）
aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> \
  --lookup-attributes AttributeKey=EventName,AttributeValue=ConsoleLogin --max-results 50 --output json \
  | jq -r '.Events[] | .CloudTrailEvent | fromjson | [.eventTime,.eventName,.eventSource,.sourceIPAddress,(.userIdentity.type // "-"),(.userIdentity.arn // "-"),(.errorCode // "-"),(.eventID // "-")] | @tsv'
aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> \
  --lookup-attributes AttributeKey=EventName,AttributeValue=CreateAccessKey --max-results 50 --output json \
  | jq -r '.Events[] | .CloudTrailEvent | fromjson | [.eventTime,.eventName,.userIdentity.arn,.sourceIPAddress,(.requestParameters.userName // "-"),(.responseElements.accessKey.accessKeyId // "-")] | @tsv'
aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> \
  --lookup-attributes AttributeKey=EventName,AttributeValue=AssumeRole --max-results 50 --output json \
  | jq -r '.Events[] | .CloudTrailEvent | fromjson | [.eventTime,.eventName,.userIdentity.arn,(.requestParameters.roleArn // "-"),(.requestParameters.roleSessionName // "-"),(.responseElements.assumedRoleUser.arn // "-"),.sourceIPAddress] | @tsv'

# 2) 日志桶/本地落盘文件：按事件类别筛选（先解压或 zcat）
zcat "<LOG_PATH>" \
  | jq -r '.Records[] | [.eventTime,.eventSource,.eventName,.awsRegion,.sourceIPAddress,(.userIdentity.type // "-"),(.userIdentity.arn // "-"),(.userIdentity.accountId // "-"),(.errorCode // "-"),(.eventCategory // "-"),.eventID] | @tsv' \
  | head -100
# 身份、策略、密钥、角色与 S3 控制面事件聚焦
zcat "<LOG_PATH>" \
  | jq -r '.Records[] | select(.eventName | test("^(ConsoleLogin|CreateUser|DeleteUser|CreateAccessKey|UpdateAccessKey|DeleteAccessKey|CreateLoginProfile|UpdateLoginProfile|DeactivateMFADevice|CreatePolicy|CreatePolicyVersion|SetDefaultPolicyVersion|AttachUserPolicy|DetachUserPolicy|AttachRolePolicy|DetachRolePolicy|PutUserPolicy|PutRolePolicy|AddUserToGroup|CreateRole|UpdateAssumeRolePolicy|AssumeRole|AssumeRoleWithSAML|AssumeRoleWithWebIdentity|GetSessionToken|GetFederationToken|PutBucketPolicy|DeleteBucketPolicy|PutBucketAcl|PutPublicAccessBlock|DeletePublicAccessBlock|PutBucketEncryption|PutBucketLogging|PutBucketVersioning|StopLogging|DeleteTrail|UpdateTrail|CreateTrail)$")) | [.eventTime,.eventName,.userIdentity.arn,(.sourceIPAddress // "-"),(.errorCode // "-"),(.requestParameters | tostring),.eventID] | @tsv' \
  | head -100

# 3) Athena：基于 CloudTrail 表做时间窗聚合（表名与列名以实际 Glue/CTAS 结构为准）
# SELECT eventtime, eventsource, eventname, awsregion, sourceipaddress, useridentity.arn,
#        requestparameters, responseelements, errorcode, eventid
# FROM <CLOUDTRAIL_TABLE>
# WHERE eventtime BETWEEN '<START_UTC>' AND '<END_UTC>'
#   AND eventname IN ('ConsoleLogin','CreateAccessKey','AttachUserPolicy','UpdateAssumeRolePolicy',
#                     'AssumeRole','PutBucketPolicy','PutPublicAccessBlock','StopLogging','DeleteTrail')
# ORDER BY eventtime DESC
# LIMIT 200;

# 4) CloudWatch Logs Insights：对已投递到日志组的 Trail 查询（替换 <LOG_GROUP>）
# fields eventTime, eventSource, eventName, awsRegion, sourceIPAddress, userIdentity.type, userIdentity.arn, errorCode
# | filter eventName in ["ConsoleLogin","CreateAccessKey","AttachUserPolicy","UpdateAssumeRolePolicy","AssumeRole","PutBucketPolicy","PutPublicAccessBlock","StopLogging","DeleteTrail"]
# | sort eventTime desc
# | limit 100
aws logs filter-log-events --profile <PROFILE> --region <REGION> --log-group-name "<LOG_GROUP>" \
  --filter-pattern '{ ($.eventName = "ConsoleLogin") || ($.eventName = "StopLogging") }' --limit 50 \
  --query 'events[].[timestamp,message]' --output text 2>/dev/null | head -40
```

参数简述：`--lookup-attributes` 每次只接受一个 `AttributeKey=AttributeValue`（事件名/来源/只读/用户名/资源/事件 ID/访问密钥 ID 等）；`--max-results` 限制返回条数；`--include-shadow-trails` 让 `describe-trails` 包含组织 Trail 影子；`--filter-pattern` 为 CloudWatch Logs 过滤语法，复杂条件应改用 Logs Insights。

## 预期输出或字段样例

- LookupEvents/jq 输出行（合成值）：`2026-01-05T00:00:00Z	s3.amazonaws.com	PutBucketPolicy	us-east-1	203.0.113.20	AWS::IAM::Role	arn:aws:sts::<ACCOUNT_ID>:assumed-role/<ROLE_NAME>/<SESSION>	<ACCOUNT_ID>	AccessDenied	Management	<EVENT_ID>`。
- 关键事件分组（字段对照以实际服务 API 为准）：

| 类别 | 典型 `eventName` | 重点字段/判读线索 |
| --- | --- | --- |
| 控制台/身份登录 | `ConsoleLogin`、`SwitchRole` | `responseElements.ConsoleLogin`（`Success`/`Failure`）、`additionalEventData.MFAUsed`、`userAgent`、`sourceIPAddress` |
| 用户与登录配置 | `CreateUser`、`DeleteUser`、`UpdateUser`、`CreateLoginProfile`、`UpdateLoginProfile`、`ChangePassword` | `requestParameters.userName`、操作者 `userIdentity.arn`、`errorCode` |
| 访问密钥与 MFA | `CreateAccessKey`、`UpdateAccessKey`、`DeleteAccessKey`、`EnableMFADevice`、`DeactivateMFADevice`、`DeleteVirtualMFADevice` | `requestParameters.userName`、`responseElements.accessKey.accessKeyId/status`；不记录密钥秘密值 |
| 策略与绑定 | `CreatePolicy`、`CreatePolicyVersion`、`SetDefaultPolicyVersion`、`AttachUserPolicy`、`AttachRolePolicy`、`PutUserPolicy`、`PutRolePolicy`、`AddUserToGroup` | `requestParameters.policyArn`/`userName`/`roleName`/`groupName`、策略文档需另查 `GetPolicyVersion` |
| 角色与信任 | `CreateRole`、`UpdateAssumeRolePolicy`、`DeleteRole`、`TagRole`、`UntagRole` | `requestParameters.roleName`、`requestParameters.policyDocument`（信任策略变更） |
| 角色切换/临时凭证 | `AssumeRole`、`AssumeRoleWithSAML`、`AssumeRoleWithWebIdentity`、`GetSessionToken`、`GetFederationToken` | `requestParameters.roleArn`、`roleSessionName`、`responseElements.assumedRoleUser.arn`、`sourceIdentity` |
| S3 对象与控制面 | `GetObject`、`PutObject`、`DeleteObject`（数据事件）；`PutBucketPolicy`、`DeleteBucketPolicy`、`PutBucketAcl`、`PutPublicAccessBlock`、`DeletePublicAccessBlock`、`PutBucketEncryption`、`PutBucketLogging`、`PutBucketVersioning`、`CreateBucket`、`DeleteBucket` | 数据事件 `requestParameters.bucketName/key`、`eventCategory: Data`；控制面看 `requestParameters` 与 `responseElements` |
| 监控自保护 | `StopLogging`、`StartLogging`、`DeleteTrail`、`UpdateTrail`、`PutEventSelectors`、`DeleteEventSelectors`、`PutInsightSelectors`；GuardDuty `DeleteDetector`/`UpdateDetector` | 变更前后是否覆盖全区域、`IsMultiRegionTrail`、日志投递失败与后续空白窗口 |

- 审计事件样例（合成）：`{"eventVersion":"1.08","eventID":"<EVENT_ID>","eventTime":"2026-01-05T00:00:00Z","eventSource":"iam.amazonaws.com","eventName":"CreateAccessKey","awsRegion":"us-east-1","sourceIPAddress":"198.51.100.15","userAgent":"aws-cli/2.x","userIdentity":{"type":"AssumedRole","principalId":"<PRINCIPAL_ID>","arn":"arn:aws:sts::<ACCOUNT_ID>:assumed-role/<ROLE_NAME>/<SESSION>","accountId":"<ACCOUNT_ID>"},"requestParameters":{"userName":"<USER>"},"responseElements":{"accessKey":{"accessKeyId":"<ACCESS_KEY_ID>","status":"Active"}},"errorCode":null,"readOnly":false,"eventCategory":"Management","tlsDetails":{"tlsVersion":"TLSv1.3","cipherSuite":"TLS_AES_128_GCM_SHA256"}}`。
- 日志对象路径形如 `s3://<BUCKET>/AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/<YYYY>/<MM>/<DD>/<ACCOUNT_ID>_CloudTrail_<REGION>_<YYYYMMDDTHHMMZ>_<RANDOM>.json.gz`；先确认 `<LOG_PATH>` 对应区域与账户，再按 `eventTime` 过滤，避免跨账户/跨区域串读。

## 失败或空结果判据

- `Unable to locate credentials`、`The config profile (<PROFILE>) could not be found`、`ExpiredToken`、`InvalidClientTokenId`：凭据/profile/会话问题；重新配置或刷新授权会话，不输出凭据内容。
- `AccessDenied`、`AccessDeniedException`、`UnauthorizedOperation`：缺少 `cloudtrail:LookupEvents` 或日志读取/Athena 权限，或 SCP/RCP 拒绝；记录命令与资源后按授权申请只读权限，不尝试绕过。
- `lookup-events` 返回空 `Events: []`：可能时间窗外、区域错误（全局服务事件在特定区域）、事件名拼写/服务未产生该类事件，或仅开启了部分事件类型；改用 S3 日志/Athena 扩大时间窗，不能直接判定未发生。
- `ValidationException`（`--lookup-attributes` 值不匹配）或 `InvalidLookupAttributesException`：键值大小写、属性名或资源 ARN 格式错误；先查单个事件名，再按 `Username`/`EventSource` 串联。
- `NoSuchBucket`/`NoSuchKey` 或 `zcat` 报文件不存在：前缀、区域、账户 ID、日期路径或对象名错误；用 `aws s3api list-objects-v2 --prefix "AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/"` 只列对象名核对（不读取对象内容）。
- `jq` 无输出或 `parse error`：`<LOG_PATH>` 为 gzip 未解压、事件非 JSONL（Athena/Insights 格式）、或 `CloudTrailEvent` 需先 `fromjson`；先用 `head`/`jq .` 确认格式再调过滤表达式。
- 日志中 `eventName` 缺失但 `eventType` 为 `AwsApiCall`：旧格式或 Insights 事件；按实际 JSON 字段调整，不能把字段差异当作无事件。
- 数据事件为空：Trail 未选择 `AWS::S3::Object` 数据事件且未启用 S3 访问日志时属已知盲区；检查 `get-event-selectors` 的 `DataResources` 后再下结论。
- 本卡命令仅在文档层面核对，实际参数支持与字段以目标账户 CLI 版本、Trail 配置和日志 schema 为准。

## 对应事件与日志字段

- CloudTrail 事件（JSON，记录位于 `<LOG_PATH>` 或 LookupEvents `CloudTrailEvent` 字符串）：
  - 通用：`eventVersion`、`eventID`（UUID，非数值 `<EVENT_ID>`）、`eventTime`、`eventSource`（`iam.amazonaws.com`、`sts.amazonaws.com`、`s3.amazonaws.com`、`cloudtrail.amazonaws.com`、`signin.amazonaws.com` 等）、`eventName`、`awsRegion`、`sourceIPAddress`、`userAgent`、`eventCategory`（`Management`/`Data`/`Insight`/`ConfigurationItem`）、`readOnly`、`errorCode`/`errorMessage`、`recipientAccountId`、`sharedEventID`、`tlsDetails`、`requestID`。
  - 身份：`userIdentity.type`（`IAMUser`/`AssumedRole`/`Root`/`AWSAccount`/`AWSService`/`FederatedUser`/`IdentityCenterUser` 等）、`userIdentity.principalId`、`userIdentity.arn`、`userIdentity.accountId`、`userIdentity.sessionContext`（`attributes`、`sessionIssuer`、`sourceIdentity`）、`userIdentity.invokedBy`、`userIdentity.onBehalfOf`。
  - 请求与结果：`requestParameters`（按 API 不同，如 `userName`、`roleName`、`policyArn`、`bucketName`、`key`）、`responseElements`（如 `ConsoleLogin`、`accessKey`、`assumedRoleUser`、`role`）、`additionalEventData`（如 `MFAUsed`、`LoginTo`）、`eventType`（`AwsApiCall`、`AwsConsoleSignIn`、`AwsServiceEvent`）。
- 日志位置与格式：S3 日志桶前缀 `AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/<YYYY>/<MM>/<DD>/`；CloudTrail-Digest 摘要文件位于 `AWSLogs/<ACCOUNT_ID>/CloudTrail-Digest/<REGION>/<YYYY>/<MM>/<DD>/`（校验日志完整性时使用）；CloudWatch Logs 组来自 Trail 配置 `CloudWatchLogsLogGroupArn`。
- 关联观测：CloudTrail Insights 事件 `insightDetails`（`eventName`、`insightType`、`statistics`、`baseline`）；S3 服务器访问日志（每请求一行，含 `Remote IP`、`Requester`、`Operation`、`Key`、`HTTP status`、`Error Code`）可补足未开启数据事件的对象访问；GuardDuty findings 与 CloudTrail 事件经 `Service.Action.AwsApiCallAction` 关联。
- 写卡时核对：IAM 事件名与字段随 AWS 服务更新，数据事件实际名称以目标账户 `eventName` 抽样为准；数值事件 ID 不适用 CloudTrail，唯一键使用 `eventID`。

## 来源与许可

- 来源：AWS CloudTrail User Guide 与 API Reference（https://docs.aws.amazon.com/awscloudtrail/latest/userguide/、https://docs.aws.amazon.com/awscloudtrail/latest/APIReference/）、CloudTrail 事件参考与事件选择器文档、AWS CLI v2 Command Reference（https://awscli.amazonaws.com/v2/documentation/api/latest/reference/cloudtrail/）、CloudWatch Logs Insights 查询语法文档、Amazon Athena User Guide。
- 版本：对照当前 AWS CloudTrail/CLI v2 文档与事件版本 1.05–1.11；具体字段与事件名以目标账户抽样结果为准。取得时间：2026-12-24。
- 许可：本卡为库内自写，采用 MIT；AWS 文档版权归 Amazon Web Services 所有，按其官网声明使用，仅作事实核对，未复制原文。第三方材料遵守原许可。
- 适用条件：仅用于本人管理或已取得书面授权的 AWS 账户只读审计；账户 ID、ARN、AccessKey 标识、IP 与真实日志属敏感信息，按授权范围采集与保存，不写入正式文档；不停止/修改 Trail、不读取 S3 对象内容、不修改任何策略。

## 证据状态

文档核对。本卡未在真实 AWS 账户或模拟环境执行查询，未采集真实 CloudTrail 日志；命令、事件名、字段与判据依据 AWS 官方文档与 CLI 参考整理，上线前需在目标账户的 CLI 版本、Trail 配置（含数据事件/Insights）与日志 schema 上复核。
