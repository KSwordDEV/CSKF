# AWS 权限与日志配置

适用系统与版本：AWS 账户（AWS CLI v2 2.x、`jq` 1.6+；IAM、CloudTrail、GuardDuty、S3 为区域/全局组合；EKS/Organizations 等可选） ｜ 权限与前提：需具备只读审计权限（`iam:Get*`/`List*`、`cloudtrail:Describe*`/`Get*`/`LookupEvents`、`guardduty:List*`/`Get*`、`s3:GetBucket*`/`ListBucket`、`sts:GetCallerIdentity` 等），跨账户需 AssumeRole 到审计角色；只读检查，不创建/删除/修改 IAM、Trail、Detector、Bucket 策略 ｜ 完整命令：见下节，覆盖身份核对、IAM 用户/策略/角色信任、CloudTrail、GuardDuty、S3 日志桶配置 ｜ 预期输出或字段样例：`aws sts get-caller-identity`、`aws iam get-role` 的 `AssumeRolePolicyDocument`、`aws cloudtrail describe-trails` 的 `IsMultiRegionTrail`/`LogFileValidationEnabled`/`S3BucketName`、`aws guardduty get-detector` 的 `Status`、`aws s3api get-public-access-block` ｜ 失败或空结果判据：`Unable to locate credentials`/`ExpiredToken` 表示未配置凭据或会话过期；`AccessDenied`/`UnauthorizedOperation` 表示权限不足或 SCP 拒绝；`NoSuchBucket`/`NoSuchEntity` 表示资源不存在或区域/账户错误；`AuthFailure` 可能为密钥无效；空列表（`length==0`）表示该区域无资源或未开启（如无 Trail/Detector），需按区域逐一确认 ｜ 对应事件与日志字段：CloudTrail 事件 JSON（`eventTime`、`eventSource`、`eventName`、`awsRegion`、`sourceIPAddress`、`userAgent`、`userIdentity.type/arn/accountId/principalId`、`requestParameters`、`responseElements`、`errorCode`、`readOnly`、`eventID`）、CloudTrail 日志路径 `s3://<BUCKET>/AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/<YYYY>/<MM>/<DD>/`、GuardDuty findings（`id`、`type`、`severity`、`resource`、`service.action`）、S3 访问日志/CloudTrail S3 数据事件 ｜ 来源与许可：AWS CLI v2 参考、AWS IAM/CloudTrail/GuardDuty/S3 官方文档、SLSA/治理文档（只读核对）；库内自写 MIT；取得 2026-12-24；仅用于授权 AWS 账户只读检查 ｜ 证据状态：文档核对

## 适用系统与版本

- AWS CLI v2 语法与输出较 v1 更统一（返回分页默认经 pager，脚本建议 `--no-cli-pager` 或 `AWS_PAGER=""`）；`jq` 用于解析 JSON。`aws --version` 确认版本。
- IAM 为全局服务，多数 `iam:*` 命令不需要 `--region`（但 CLI 需有效默认区域或显式区域以避免配置错误）；CloudTrail/GuardDuty/S3 API 需指定或使用默认 `--region`，`<REGION>` 占位按资产所在区域替换。
- 组织环境需关注 SCP 与资源控制策略（RCP）；账户内检查看不到 SCP 限制，需组织管理账户侧核对（`aws organizations list-policies-for-target` 等，需相应权限，本卡列出方向）。
- GuardDuty 在新区域可能需要显式启用；S3 日志桶可能与 Trail 账户分离（跨账户投递），检查时需以 `describe-trails` 的 `S3BucketName`/`CloudWatchLogsLogGroupArn` 为准。

## 权限与前提

- 只读审计推荐使用专用只读角色（如 `SecurityAudit` 托管策略 + 必要 `s3:GetBucketPolicy`/`s3:GetBucketAcl`/`s3:GetBucketPublicAccessBlock`/`s3:GetEncryptionConfiguration`/`s3:GetBucketVersioning`/`s3:GetLifecycleConfiguration` 等）；本卡不提供权限修改命令。
- 多账户/多区域：`aws organizations list-accounts` 与 `aws ec2 describe-regions --all-regions` 列出范围；跨账户用 `--profile <PROFILE>` 或 `--role-arn <AUDIT_ROLE_ARN>` + `--role-session-name <SESSION_NAME>`（需授权与信任）。
- 只读边界：不调用 `Put*`/`Create*`/`Update*`/`Delete*`/`Attach*`/`Detach*`/`GenerateCredentialReport`（会写入报告）等写操作，不创建访问密钥，不读对象内容（只列元数据）；不把真实账户 ID、ARN、bucket 名、访问密钥写入正式文档，统一用占位符。
- 占位符 `<PROFILE>`、`<ACCOUNT_ID>`、`<REGION>`、`<USER>`、`<ROLE_NAME>`、`<POLICY_ARN>`、`<VERSION_ID>`、`<TRAIL_NAME>`、`<DETECTOR_ID>`、`<BUCKET>`、`<JOB_ID>` 按现场替换。
- 运行时凭据通过 AWS CLI 配置文件、环境变量或 SSO/角色会话提供，不落盘到命令参数或本文档。

## 完整命令

```bash
# 0) CLI 与身份核对：确认当前 profile、账户、主体与默认区域
aws --version
aws configure list-profiles
AWS_PAGER="" aws sts get-caller-identity --profile <PROFILE> --output json
# 可选：跨账户只读审计角色会话（需已授权）
# AWS_PAGER="" aws sts assume-role --role-arn <AUDIT_ROLE_ARN> --role-session-name <SESSION_NAME> --profile <PROFILE> --output json
aws ec2 describe-regions --profile <PROFILE> --query 'Regions[?OptInStatus==`opt-in-not-required`].RegionName' --output text 2>/dev/null

# 1) IAM 用户、密钥与密码策略：活跃用户、AccessKey 年龄、MFA/密码策略（不读取密钥明文）
AWS_PAGER="" aws iam list-users --profile <PROFILE> --query 'Users[*].[UserName,CreateDate,PasswordLastUsed]' --output table
AWS_PAGER="" aws iam list-access-keys --profile <PROFILE> --user-name <USER> --query 'AccessKeyMetadata[*].[AccessKeyId,Status,CreateDate]' --output table
AWS_PAGER="" aws iam get-account-summary --profile <PROFILE> --query 'SummaryMap.{Users:Users,AccessKeysPerUserQuota:AccessKeysPerUserQuota,MFAEnabled:MFADevicesInUse,AccountMFAEnabled:AccountMFAEnabled}' --output json
AWS_PAGER="" aws iam get-account-password-policy --profile <PROFILE> --output json 2>&1
AWS_PAGER="" aws iam list-virtual-mfa-devices --profile <PROFILE> --query 'VirtualMFADevices[*].[SerialNumber,User.UserName]' --output table 2>/dev/null | head -40

# 2) IAM 策略与绑定：客户自定义策略、通配管理员策略、实体绑定关系、已附加策略版本
AWS_PAGER="" aws iam list-policies --scope Local --profile <PROFILE> --query 'Policies[*].[PolicyName,Arn,AttachmentCount,CreateDate]' --output table
# 取某策略默认版本（DefaultVersionId 从 get-policy 获取），检查 Statement 中 Action/Resource 是否含 "*"
AWS_PAGER="" aws iam get-policy --policy-arn <POLICY_ARN> --profile <PROFILE> --query 'Policy.{Name:PolicyName,Default:DefaultVersionId,Attachments:AttachmentCount}'
AWS_PAGER="" aws iam get-policy-version --policy-arn <POLICY_ARN> --version-id <VERSION_ID> --profile <PROFILE> --query 'PolicyVersion.Document' --output json
# 批量扫描客户自定义策略的默认版本中是否含 Action:* / Resource:*（逐策略请求，注意限速）
for arn in $(AWS_PAGER="" aws iam list-policies --scope Local --profile <PROFILE> --query 'Policies[].Arn' --output text); do
  ver=$(AWS_PAGER="" aws iam get-policy --policy-arn "$arn" --profile <PROFILE> --query 'Policy.DefaultVersionId' --output text)
  AWS_PAGER="" aws iam get-policy-version --policy-arn "$arn" --version-id "$ver" --profile <PROFILE> --query 'PolicyVersion.Document' --output json \
    | jq -r --arg arn "$arn" '([.Statement[] | (.Action | if type=="string" then [.] else . end) | .[]] | any(. == "*")) as $allAction | ([.Statement[] | (.Resource | if type=="string" then [.] else . end) | .[]] | any(. == "*")) as $allRes | select($allAction and $allRes) | "\($arn)\tAction*\tResource*"' 2>/dev/null
done | head -40
# 实体绑定：指定用户/角色、策略被哪些实体使用、权限边界
AWS_PAGER="" aws iam list-attached-user-policies --user-name <USER> --profile <PROFILE> --output table 2>/dev/null
AWS_PAGER="" aws iam list-attached-role-policies --role-name <ROLE_NAME> --profile <PROFILE> --output table 2>/dev/null
AWS_PAGER="" aws iam list-entities-for-policy --policy-arn <POLICY_ARN> --profile <PROFILE> --output json
AWS_PAGER="" aws iam list-users --profile <PROFILE> --query 'Users[?PermissionsBoundary==null].[UserName]' --output text 2>/dev/null
# 内联策略与用户/角色列表
AWS_PAGER="" aws iam list-users --profile <PROFILE> --output json | jq -r '.Users[] | [.UserName, .Path, (.PermissionsBoundary.PermissionsBoundaryArn // "-"), (.Tags // [] | map("\(.Key)=\(.Value)") | join(","))] | @tsv' | head -60
AWS_PAGER="" aws iam list-roles --profile <PROFILE> --query 'Roles[*].[RoleName,CreateDate,MaxSessionDuration,RoleLastUsed.LastUsedDate]' --output table 2>/dev/null | head -60

# 3) 角色信任策略：谁可以 AssumeRole，重点看 Principal "*" 且无 Condition、跨账户信任、GitHub/OIDC 信任条件
AWS_PAGER="" aws iam get-role --role-name <ROLE_NAME> --profile <PROFILE> --query 'Role.{Name:RoleName,Trust:AssumeRolePolicyDocument,MaxSession:MaxSessionDuration}' --output json
# 扫描信任主体为 "*" 或含 sts:AssumeRole 且无 aws:SourceAccount/ExternalId/条件约束的角色（注意 JSON 中 Principal 可能为字符串或对象）
AWS_PAGER="" aws iam list-roles --profile <PROFILE> --output json | jq -r '.Roles[] | select((.AssumeRolePolicyDocument.Statement // []) | any(.Principal == "*" or ((.Principal.AWS? // "") | tostring | test("^\\*$")))) | "\(.RoleName)\t\(.CreateDate)"' | head -40
# OIDC / SAML 提供方与信任角色（联合身份入口）
AWS_PAGER="" aws iam list-open-id-connect-providers --profile <PROFILE> --output json 2>/dev/null | head -40
AWS_PAGER="" aws iam list-saml-providers --profile <PROFILE> --output json 2>/dev/null | head -40
# IAM Access Analyzer（如已启用，看外部可访问资源发现）
AWS_PAGER="" aws accessanalyzer list-analyzers --profile <PROFILE> --region <REGION> --query 'analyzers[*].[name,arn,status,type]' --output table 2>/dev/null
for a in $(AWS_PAGER="" aws accessanalyzer list-analyzers --profile <PROFILE> --region <REGION> --query 'analyzers[].arn' --output text 2>/dev/null); do
  AWS_PAGER="" aws accessanalyzer list-findings --analyzer-arn "$a" --profile <PROFILE> --region <REGION> --query 'findings[*].[id,resourceType,status,principal]' --output table 2>/dev/null
done | head -40
# 组织 SCP（仅组织管理账户或有权限的委托管理员可查；无权限会返回 AccessDenied）
AWS_PAGER="" aws organizations list-policies --filter SERVICE_CONTROL_POLICY --profile <PROFILE> --query 'Policies[*].[Name,Id,AwsManaged]' --output table 2>/dev/null

# 4) CloudTrail 配置与最近事件：Trail 是否存在、多区域、日志校验、事件选择器、投递状态
AWS_PAGER="" aws cloudtrail describe-trails --profile <PROFILE> --region <REGION> --include-shadow-trails --output json
AWS_PAGER="" aws cloudtrail describe-trails --profile <PROFILE> --region <REGION> --query 'trailList[*].[Name,HomeRegion,IsMultiRegionTrail,LogFileValidationEnabled,IncludeGlobalServiceEvents,S3BucketName,CloudWatchLogsLogGroupArn]' --output table
AWS_PAGER="" aws cloudtrail get-trail-status --name <TRAIL_NAME> --profile <PROFILE> --region <REGION> --query '{IsLogging:IsLogging,LatestDeliveryTime:LatestDeliveryTime,LatestDeliveryAttemptSucceeded:LatestDeliveryAttemptSucceeded,LatestDeliveryError:LatestDeliveryError,LatestNotificationError:LatestNotificationError}' --output json
AWS_PAGER="" aws cloudtrail get-event-selectors --trail-name <TRAIL_NAME> --profile <PROFILE> --region <REGION> --output json
AWS_PAGER="" aws cloudtrail list-trails --profile <PROFILE> --region <REGION> --query 'Trails[*].[Name,HomeRegion]' --output table 2>/dev/null
# 事件历史查询（LookupEvents 只保留有限窗口，通常 90 天；最新事件、控制台登录、权限/策略变更、关闭 Trail/GuardDuty）
AWS_PAGER="" aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> --max-results 20 --query 'Events[*].[EventTime,EventName,Username,Resources[0].ResourceName]' --output table
AWS_PAGER="" aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> --lookup-attributes AttributeKey=EventName,AttributeValue=ConsoleLogin --max-results 20 --query 'Events[*].[EventTime,EventName,Username,CloudTrailEvent]' --output json | jq -r '.[] | "\(.[0])\t\(.[1])\t\(.[2])\t\(.[3] | fromjson | [.sourceIPAddress,.userAgent,.responseElements.ConsoleLogin // "-"] | @tsv)"' 2>/dev/null | head -20
AWS_PAGER="" aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> --lookup-attributes AttributeKey=EventName,AttributeValue=StopLogging --max-results 20 --query 'Events[*].[EventTime,EventName,Username]' --output table
AWS_PAGER="" aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> --lookup-attributes AttributeKey=EventName,AttributeValue=DeleteTrail --max-results 20 --query 'Events[*].[EventTime,EventName,Username]' --output table

# 5) GuardDuty：Detector 是否启用、数据源与发布频率、未处理 findings 汇总
AWS_PAGER="" aws guardduty list-detectors --profile <PROFILE> --region <REGION> --query 'DetectorIds' --output text
AWS_PAGER="" aws guardduty get-detector --detector-id <DETECTOR_ID> --profile <PROFILE> --region <REGION> --query '{Status:Status,FindingPublishingFrequency:FindingPublishingFrequency,DataSources:DataSources,Features:Features,ServiceRole:ServiceRole,UpdatedAt:UpdatedAt}' --output json
AWS_PAGER="" aws guardduty list-findings --detector-id <DETECTOR_ID> --profile <PROFILE> --region <REGION> --finding-criteria '{"Criterion":{"service.archived":{"Eq":["false"]}}}' --max-results 20 --query 'FindingIds' --output text 2>/dev/null
for fid in $(AWS_PAGER="" aws guardduty list-findings --detector-id <DETECTOR_ID> --profile <PROFILE> --region <REGION> --max-results 20 --query 'FindingIds[]' --output text 2>/dev/null); do echo "$fid"; done | head -20
# 取若干 findings 的字段摘要（type/severity/resource/region/updatedAt）
AWS_PAGER="" aws guardduty get-findings --detector-id <DETECTOR_ID> --profile <PROFILE> --region <REGION> --finding-ids <FINDING_ID> --query 'Findings[*].{Type:Type,Severity:Severity,Region:Region,UpdatedAt:UpdatedAt,Resource:Resource}' --output json | head -80
# 多区域检查 Detector 是否启用（逐区域；未启用会返回空或错误）
for r in $(AWS_PAGER="" aws ec2 describe-regions --profile <PROFILE> --query 'Regions[].RegionName' --output text 2>/dev/null); do
  printf '%s\t%s\n' "$r" "$(AWS_PAGER="" aws guardduty list-detectors --profile <PROFILE> --region "$r" --query 'DetectorIds' --output text 2>/dev/null)"
done | head -40

# 6) S3 日志桶配置：策略、ACL、公共访问块、加密、版本化、生命周期与对象投递抽样
AWS_PAGER="" aws s3api get-bucket-location --bucket <BUCKET> --profile <PROFILE> --output text
AWS_PAGER="" aws s3api get-bucket-policy --bucket <BUCKET> --profile <PROFILE> --output json 2>&1
AWS_PAGER="" aws s3api get-bucket-acl --bucket <BUCKET> --profile <PROFILE> --output json 2>&1 | head -40
AWS_PAGER="" aws s3api get-public-access-block --bucket <BUCKET> --profile <PROFILE> --output json 2>&1
AWS_PAGER="" aws s3api get-bucket-versioning --bucket <BUCKET> --profile <PROFILE> --output text
AWS_PAGER="" aws s3api get-bucket-encryption --bucket <BUCKET> --profile <PROFILE> --output json 2>&1
AWS_PAGER="" aws s3api get-bucket-lifecycle-configuration --bucket <BUCKET> --profile <PROFILE> --output json 2>&1 | head -60
AWS_PAGER="" aws s3api get-bucket-logging --bucket <BUCKET> --profile <PROFILE> --output json 2>&1
# 检查 CloudTrail 投递对象是否存在与最新日期（只列对象名，不读内容；限前缀与条数）
AWS_PAGER="" aws s3api list-objects-v2 --bucket <BUCKET> --profile <PROFILE> --prefix "AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/" --max-items 20 --query 'Contents[*].[LastModified,Key,Size]' --output table 2>/dev/null
# 检查 CloudTrail 对象前缀下是否存在 digest/日志校验文件
AWS_PAGER="" aws s3api list-objects-v2 --bucket <BUCKET> --profile <PROFILE> --prefix "AWSLogs/<ACCOUNT_ID>/CloudTrail-Digest/" --max-items 10 --query 'Contents[*].[LastModified,Key]' --output table 2>/dev/null
```

## 预期输出或字段样例

- `aws sts get-caller-identity` 输出形如 `{"UserId":"AROA...:<SESSION>","Account":"<ACCOUNT_ID>","Arn":"arn:aws:sts::<ACCOUNT_ID>:assumed-role/<ROLE_NAME>/<SESSION>"}`；未知账户或意外主体说明 profile 配置错误。
- `aws iam list-users --query ... --output table` 列 `UserName CreateDate PasswordLastUsed`，未使用过密码的用户可能显示 `None`；`list-access-keys` 输出 `AccessKeyId Status CreateDate`，重点看 `Active` 且创建时间久远的密钥。
- `get-policy-version` 输出策略文档 JSON 形如 `{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"*","Resource":"*"}]}`；出现 `Effect":"Allow"` 且 `Action`/`Resource` 均为 `*`（且无 `Condition`/`NotAction` 限制）为高权限策略，需要核对绑定主体（但需注意 `Deny`/条件/边界可能抵消）。
- `get-role` 输出 `AssumeRolePolicyDocument` 形如 `{"Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}`；风险形态如 `"Principal":"*"` 且无 `"Condition"`、或 `Principal":{"AWS":"arn:aws:iam::<OTHER_ACCOUNT_ID>:root"}` 无 `ExternalId`/`aws:PrincipalArn` 条件。
- `describe-trails` 输出形如：`{"Name":"<TRAIL_NAME>","S3BucketName":"<BUCKET>","IsMultiRegionTrail":true,"LogFileValidationEnabled":true,"IncludeGlobalServiceEvents":true,"CloudWatchLogsLogGroupArn":"arn:aws:logs:<REGION>:<ACCOUNT_ID>:log-group:<GROUP>","HomeRegion":"<REGION>"}`；`get-trail-status` 输出 `IsLogging: true`、`LatestDeliveryTime` 为近期时间、`LatestDeliveryAttemptSucceeded: true`；`IsLogging: false` 或 `LatestDeliveryError` 非空为异常。
- `get-event-selectors` 输出 `EventSelectors` 含 `ReadWriteType`（`All`/`ReadOnly`/`WriteOnly`）、`IncludeManagementEvents`、`DataResources`（如 `AWS::S3::Object`、`AWS::Lambda::Function`）；无数据事件选择器表示 S3 对象级访问不记录在 Trail（需 CloudTrail data events 或 S3 访问日志）。
- CloudTrail 事件样例（合成值）：`{"eventVersion":"1.08","eventTime":"2026-01-05T00:00:00Z","eventSource":"iam.amazonaws.com","eventName":"CreateAccessKey","awsRegion":"<REGION>","sourceIPAddress":"192.0.2.10","userAgent":"aws-cli/2.x","userIdentity":{"type":"IAMUser","principalId":"<PRINCIPAL_ID>","arn":"arn:aws:iam::<ACCOUNT_ID>:user/<USER>","accountId":"<ACCOUNT_ID>"},"requestParameters":{"userName":"<USER>"},"responseElements":{"accessKey":{"accessKeyId":"<KEY_ID>","status":"Active"}},"eventID":"<EVENT_ID>","readOnly":false}`。
- CloudTrail 日志桶路径形如 `AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/<YYYY>/<MM>/<DD>/<ACCOUNT_ID>_CloudTrail_<REGION>_<YYYYMMDDTHHMMZ>_<RANDOM>.json.gz`；摘要文件路径 `AWSLogs/<ACCOUNT_ID>/CloudTrail-Digest/<REGION>/<YYYY>/<MM>/<DD>/...json.gz`。
- `guardduty get-detector` 输出形如 `{"Status":"ENABLED","FindingPublishingFrequency":"SIX_HOURS","DataSources":{"CloudTrail":{"Status":"ENABLED"},"DNSLogs":{"Status":"ENABLED"},"FlowLogs":{"Status":"ENABLED"},"S3Logs":{"Status":"ENABLED"},"Kubernetes":{"AuditLogs":{"Status":"ENABLED"}},"MalwareProtection":{...}}}`（数据源字段随 GuardDuty 版本/功能启用情况变化，以实际 JSON 为准）；`Status: DISABLED` 或区域无 Detector 需核对是否在组织级委托管理员统一启用。
- GuardDuty finding 样例（合成）：`{"Type":"UnauthorizedAccess:IAMUser/InstanceCredentialExfiltration.OutsideAWS","Severity":8.0,"Region":"<REGION>","Resource":{"ResourceType":"AccessKey","AccessKeyDetails":{"UserName":"<USER>"}},"Service":{"Action":{"ActionType":"AWS_API_CALL","AwsApiCallAction":{"Api":"<API>","RemoteIpDetails":{"IpAddressV4":"203.0.113.20"}}}},"UpdatedAt":"2026-01-05T00:00:00Z"}`。
- `get-public-access-block` 输出 `{"PublicAccessBlockConfiguration":{"BlockPublicAcls":true,"IgnorePublicAcls":true,"BlockPublicPolicy":true,"RestrictPublicBuckets":true}}`；任一 `false` 需核对；`get-bucket-versioning` 输出 `Enabled`（未启用则空）；`get-bucket-encryption` 输出 `AppliedServerSideEncryptionRules` 含 `AES256`/`aws:kms`；`get-bucket-policy` 中 CloudTrail 投递权限应限定 `Service: cloudtrail.amazonaws.com` 与 `aws:SourceArn`/`aws:SourceAccount` 条件，`Principal: "*"` 且无条件的桶策略/ACL 公共读为高风险。
- 典型异常：存在未开启 MFA 的管理员用户或长期未轮换密钥；本地策略允许 `*:*` 绑定到用户/角色；角色信任 `Principal:"*"` 无 Condition；账户缺少覆盖全区域/全局服务的 CloudTrail，或 `IsLogging:false`、日志校验未启用、未开启 CloudWatch Logs 告警；GuardDuty 在部分区域未启用或数据源关闭；S3 日志桶未阻止公共访问、未启用版本化/加密、生命周期过短或策略允许非预期主体写入/删除；无 CloudTrail S3 数据事件与 S3 访问日志则对象级访问不可见；存在 `StopLogging`/`DeleteTrail`/`PutBucketPolicy`/`CreateAccessKey` 等最近事件需结合操作者核实。

## 失败或空结果判据

- `Unable to locate credentials` / `The config profile (<PROFILE>) could not be found`：未配置 AWS CLI 凭据或 profile 名称错误；检查 `~/.aws/config`、`~/.aws/credentials`、环境变量与 SSO 登录状态（不输出密钥内容）。
- `ExpiredToken` / `InvalidClientTokenId`：临时会话过期或密钥无效；重新获取授权会话；不要使用来源不明密钥。
- `AccessDenied` / `UnauthorizedOperation` / `AccessDeniedException`：当前主体缺少只读权限或被 SCP/RCP/资源策略拒绝；记录命令与资源，按授权申请只读权限，不尝试提权或绕过。
- `NoSuchBucket`、`NoSuchEntity`、`NotFoundException`：Bucket/策略/角色/Trail/Detector ID 不存在或区域/账户上下文错误；核对 `sts get-caller-identity` 与 `--region` 后重试。
- `get-bucket-policy` 返回 `NoSuchBucketPolicy`：桶无策略，不代表无风险（还需检查 ACL、公共访问块与桶所有者强制）；`get-bucket-acl` 旧账户可能仍有 ACL 依赖。
- `get-account-password-policy` 返回 `NoSuchEntity`：账户未设置自定义密码策略（使用 AWS 默认策略），需核对是否符合组织基线。
- `list-detectors` 返回空文本或元数据：该区域未启用 GuardDuty；多区域循环中空结果需与组织委托管理员配置确认（可能由组织统一配置，子账户不可见/不可改）。
- `lookup-events` 只返回最近 90 天且可能延迟数分钟，历史检索需查 CloudTrail 日志桶或 CloudWatch Logs/Athena；空结果不等于未发生，需确认时间窗、区域（CloudTrail LookupEvents 默认按调用区域，全球服务事件在 us-east-1 等，需核对 `--region`）与权限。
- 策略/角色数组 `jq` 得到 `null` 或空：部分字段（如 `Tags`、`AssumeRolePolicyDocument.Statement` 为单对象/数组差异、`Policies` 为空）需按实际 JSON 调整；先 `head`/`jq .` 查看结构再写过滤表达式。
- `describe-trails` 未加 `--include-shadow-trails` 时可能只返回当前区域 HomeRegion 的 Trail；需按区域与 shadow trail 核对组织 Trail 的覆盖，避免误判“无 Trail”。
- 所有 ACL/公共访问/加密/版本化检查结果只反映配置；访问是否真正生效取决于桶策略、账户级公共访问块、IAM 与 CloudFront/OAC 等组合，需人工核对条件键与主体关系，不将单字段空值作为结论。

## 对应事件与日志字段

- CloudTrail 事件结构（管理事件/数据事件/S3 访问日志）：
  - 通用字段：`eventVersion`、`eventID`、`eventTime`、`eventSource`（如 `iam.amazonaws.com`、`s3.amazonaws.com`、`sts.amazonaws.com`、`cloudtrail.amazonaws.com`、`guardduty.amazonaws.com`）、`eventName`（如 `ConsoleLogin`、`CreateAccessKey`、`AttachUserPolicy`、`PutBucketPolicy`、`StopLogging`、`DeleteTrail`、`AssumeRole`）、`awsRegion`、`sourceIPAddress`（可能为 AWS 服务或 `AWS Internal`）、`userAgent`、`userIdentity.type`（`IAMUser`/`AssumedRole`/`Root`/`AWSService`/`FederatedUser`）、`userIdentity.arn`、`userIdentity.accountId`、`userIdentity.principalId`、`userIdentity.sessionContext`、`requestParameters`、`responseElements`、`errorCode`/`errorMessage`、`readOnly`、`recipientAccountId`、`sharedEventID`、`eventCategory`（`Management`/`Data`/`Insights`）、`tlsDetails`。
  - 关注事件示例：`ConsoleLogin`（看 `responseElements.ConsoleLogin`=`Success`/`Failure`、`additionalEventData.MFAUsed`）、`CreateUser`/`CreateAccessKey`/`AttachUserPolicy`/`AttachRolePolicy`/`PutUserPolicy`/`UpdateAssumeRolePolicy`、`DeleteTrail`/`StopLogging`/`UpdateTrail`、`PutBucketAcl`/`PutBucketPolicy`/`DeleteBucketPolicy`/`PutPublicAccessBlock`、`DisableGuardDuty`/`DeleteDetector`、`UpdateDetector`。
  - 日志位置（占位）：S3 `s3://<BUCKET>/AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/<YYYY>/<MM>/<DD>/*.json.gz`；CloudTrail-Digest 摘要文件位于 `AWSLogs/<ACCOUNT_ID>/CloudTrail-Digest/<REGION>/<YYYY>/<MM>/<DD>/`；CloudWatch Logs 组 `<LOG_GROUP>`（来自 trail 配置的 `CloudWatchLogsLogGroupArn`）。
- GuardDuty：
  - Finding 字段：`Id`、`Type`（如 `Recon:IAMUser/UserPermissions`、`UnauthorizedAccess:IAMUser/InstanceCredentialExfiltration.OutsideAWS`、`Persistence:IAMUser/UserPermissions`）、`Severity`（0.0–10.0，7–8.9 High、9+ Critical）、`Region`、`AccountId`、`Resource`（`ResourceType`、`AccessKeyDetails`、`InstanceDetails`、`S3BucketDetails`）、`Service.Action`（`ActionType`、`AwsApiCallAction`、`NetworkConnectionAction`、`PortProbeAction`）、`Service.ResourceRole`、`UpdatedAt`、`CreatedAt`、`Partition`、`SchemaVersion`。
  - 导出与归档：GuardDuty findings 可导出/流式到 S3（`ExportFindings`/EventBridge 到 SQS/SNS/Lambda），本卡不执行导出；需核对组织的 findings 发布频率与导出配置。
- S3 访问日志与数据事件：
  - S3 服务器访问日志为文本（每条请求一行），字段含 `Bucket Owner`、`Bucket`、`Request Time`、`Remote IP`、`Requester`、`Request ID`、`Operation`、`Key`、`Request-URI`、`HTTP status`、`Error Code`、`Bytes Sent`、`Total Time`；需在桶属性中启用并指定目标桶/前缀（本卡只检查配置，不开启）。
  - CloudTrail S3 数据事件（如已启用）记录 `eventCategory: Data`、`eventName`（`GetObject`/`PutObject`/`DeleteObject` 等）、`requestParameters.bucketName`/`key`，用于对象级取证。
- 组织与治理：AWS Organizations 的 SCP 变更记录在管理账户的 CloudTrail（`organizations.amazonaws.com`）；GuardDuty 委托管理员、Security Hub、Config 的记录同类核对（本卡未展开，按需扩展）。

## 来源与许可

- 依据：AWS CLI Command Reference v2（https://awscli.amazonaws.com/v2/documentation/api/latest/reference/）；AWS IAM User Guide（https://docs.aws.amazon.com/IAM/latest/UserGuide/）；AWS CloudTrail User Guide 与 API 参考（https://docs.aws.amazon.com/awscloudtrail/latest/userguide/）；Amazon GuardDuty User Guide（https://docs.aws.amazon.com/guardduty/latest/ug/）；Amazon S3 User Guide 与 API 参考（https://docs.aws.amazon.com/AmazonS3/latest/userguide/）；AWS Organizations User Guide；IAM Access Analyzer 文档。
- 版本：对照 AWS CLI v2 与上述服务当前文档；GuardDuty `DataSources`/`Features` 字段随功能发布变化，CloudTrail 事件版本 `eventVersion` 常见 1.05–1.11，S3 公共访问块/加密/生命周期 API 以当前 API 为准。取得时间：2026-12-24；个别 CLI 输出字段与托管策略名称需在目标账户 CLI 版本核对。
- 许可：本卡为库内自写，采用 MIT；AWS 文档版权归 Amazon Web Services 所有（文档通常为 CC BY-SA 4.0，需以官网声明为准），仅作事实核对，未复制原文。第三方材料遵守原许可。
- 适用条件：仅用于本人管理或已取得书面授权的 AWS 账户只读安全检查；账户 ID、ARN、Bucket、AccessKey 与实际事件属敏感信息，按授权范围采集，不写入正式文档；不创建/修改/删除资源，不读取 S3 对象内容与 Secret 明文；任何配置变更（启用 CloudTrail/GuardDuty、收紧桶策略、轮换密钥）需另行授权并准备回滚。

## 证据状态

文档核对。本卡未在真实 AWS 账户或模拟环境（如 LocalStack）执行命令，未采集真实 API 输出；所有命令、字段与判据依据 AWS CLI 参考与官方文档整理，上线前需在目标账户权限、区域与 CLI 版本上复核输出结构与字段差异。
