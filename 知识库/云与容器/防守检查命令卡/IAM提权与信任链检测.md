# 云 IAM 提权路径与跨账号信任链检测

适用系统与版本：AWS CLI v2 2.x（`iam`、`sts`、`cloudtrail`、`accessanalyzer`）、`jq` 1.6+；兼列 Azure RBAC/Entra、GCP IAM 的只读对照方向；以现场云厂商与 CLI 版本为准 ｜ 权限与前提：只读审计权限（AWS `iam:Get*`/`List*`/`SimulatePrincipalPolicy`、`sts:GetCallerIdentity`、`cloudtrail:LookupEvents`、`accessanalyzer:List*`/`Get*`；跨账户需已授权的审计角色 AssumeRole）；本卡只读，不创建/修改策略、角色信任、密钥或组织 SCP ｜ 完整命令：见下节，覆盖角色信任策略与跨账号主体扫描、权限边界与策略模拟、AssumeRole/策略变更审计查询、策略权限扩散路径核对与规则方向 ｜ 预期输出或字段样例：`aws iam get-role` 的 `AssumeRolePolicyDocument`、`aws iam simulate-principal-policy` 的 `EvalDecision`、CloudTrail `AssumeRole`/`UpdateAssumeRolePolicy`/`AttachUserPolicy` 的 `userIdentity`/`requestParameters`/`sourceIPAddress` ｜ 失败或空结果判据：`Unable to locate credentials`/`ExpiredToken` 表示凭据缺失或过期；`AccessDenied`/`UnauthorizedOperation` 权限不足或 SCP 拒绝；策略模拟返回 `implicitDeny` 表示当前无该权限（不等于后续无法被授权）；`lookup-events` 仅覆盖有限窗口，空结果不等于未发生 ｜ 对应事件与日志字段：CloudTrail（`eventTime`、`eventSource`、`eventName`、`awsRegion`、`sourceIPAddress`、`userAgent`、`userIdentity.type/arn/accountId`、`requestParameters`、`responseElements`、`errorCode`、`eventID`）；Azure Activity Log（`operationName`、`caller`、`resourceId`、`properties`）；GCP Cloud Audit Logs（`protoPayload.methodName`、`authenticationInfo.principalEmail`、`resourceName`）；日志路径 `<LOG_PATH>`、`s3://<BUCKET>/AWSLogs/<ACCOUNT_ID>/CloudTrail/` ｜ 来源与许可：AWS IAM/STS/CloudTrail/Access Analyzer 官方文档、Azure RBAC/Activity Log 与 GCP IAM/Audit Logs 文档、MITRE ATT&CK T1078.004、T1098、T1550；库内自写 MIT；取得 2026-12-24；仅用于授权账户只读检查 ｜ 证据状态：文档核对

## 适用系统与版本

- 云 IAM 提权路径指主体通过现有权限组合获得更高权限（如 `iam:PassRole` + 计算服务角色、`iam:AttachRolePolicy`/`PutRolePolicy`、`iam:CreateAccessKey`、`sts:AssumeRole` 到高权限角色、信任策略放宽），跨账号信任链指角色信任策略或组织/外部身份允许来自其他账号的主体代入。
- 配置面与审计面需同时核对：配置面回答「谁理论上能做什么」，审计面回答「谁实际做了什么」；`iam:SimulatePrincipalPolicy` 只按当前策略评估，不考虑未来策略变更、资源策略与组织 SCP 的组合效果，需与 `Access Analyzer` 发现联动。
- AWS、Azure、GCP 的对应概念不同：AWS 为 IAM 角色信任策略 `AssumeRolePolicyDocument` 与 STS `AssumeRole`；Azure 为角色分配 `roleAssignments` 与跨租户/托管身份；GCP 为 `iam.serviceAccounts.actAs`、`setIamPolicy` 与服务账号模拟（`generateAccessToken`/`impersonate`）。本卡以 AWS 命令为主，附 Azure/GCP 只读方向，具体 API 字段写卡时核对。
- 与 [AWS 权限与日志配置](AWS.md)、[云日志减弱检测](云日志减弱检测.md) 互补，避免重复计数。

## 权限与前提

- 只读审计角色建议使用 `SecurityAudit` 加必要 `iam:SimulatePrincipalPolicy`、`accessanalyzer:List*` 权限；跨账户检查需目标账户已授权审计角色，不绕过信任关系。
- 多账户/多区域先核对 `sts get-caller-identity` 与 `--region`，避免把其它区域事件误判为无活动。
- 只读边界：不调用 `PutRolePolicy`/`UpdateAssumeRolePolicy`/`Attach*`/`CreateAccessKey`/`AssumeRole` 做验证（获取审计角色会话属已授权的前提，不作为检测动作）；策略模拟只读，不产生权限变更。
- 占位符 `<PROFILE>`、`<ACCOUNT_ID>`、`<OTHER_ACCOUNT_ID>`、`<REGION>`、`<ROLE_NAME>`、`<USER>`、`<POLICY_ARN>`、`<PRINCIPAL_ARN>`、`<BUCKET>`、`<LOG_PATH>` 按现场替换；示例 IP 用 RFC 5737 文档网段。

## 完整命令

```bash
# 0) 身份与区域核对
aws --version
AWS_PAGER="" aws sts get-caller-identity --profile <PROFILE> --output json

# 1) 角色信任策略与跨账号主体扫描（只列元数据与信任文档，不读密钥）
AWS_PAGER="" aws iam get-role --role-name <ROLE_NAME> --profile <PROFILE> --query 'Role.{Name:RoleName,Trust:AssumeRolePolicyDocument,MaxSession:MaxSessionDuration,PermissionsBoundary:PermissionsBoundary}' --output json
# 扫描信任主体为 "*" 或指向外部账号根/主体的角色（按实际 JSON 结构调整表达式）
AWS_PAGER="" aws iam list-roles --profile <PROFILE> --output json | jq -r '.Roles[] |
  select(([.AssumeRolePolicyDocument.Statement[]?] | any(
    (.Principal == "*") or ((.Principal.AWS? | tostring) | test("\\*|<OTHER_ACCOUNT_ID>")) or
    ((.Condition // {}) | length == 0 and (.Action | tostring | test("AssumeRole")))
  ))) | "\(.RoleName)\t\(.CreateDate)\t\(.AssumeRolePolicyDocument | tostring)"' | head -40

# 2) 权限扩散面：高权限策略与客户自定义策略中的通配项、内联策略与权限边界
AWS_PAGER="" aws iam get-account-authorization-details --profile <PROFILE> --output json > /tmp/iam_auth.json
jq -r '.Policies[] | select(.Scope=="Local") | [.PolicyName,.Arn,.AttachmentCount,.DefaultVersionId] | @tsv' /tmp/iam_auth.json | head -40
jq -r '.Roles[] | select(.PermissionsBoundary == null) | [.RoleName,.Path,(.AttachedManagedPolicies | length)] | @tsv' /tmp/iam_auth.json | head -40
jq -r '.Users[] | select(.PermissionsBoundary == null) | [.UserName,.Path,(.AttachedManagedPolicies | length)] | @tsv' /tmp/iam_auth.json | head -40
jq -r '.Policies[] | select(.Scope=="Local") | .PolicyVersionList[] | select(.IsDefaultVersion==true) |
  select((.Document.Statement | tostring | test("iam:PassRole|iam:Attach|iam:Put|sts:AssumeRole|iam:CreateAccessKey|\\\"Action\\\":\\\"\\\\*\\\""))) |
  [.Document.Version] | @tsv' /tmp/iam_auth.json | head -20

# 3) 策略模拟：只读核对某主体是否具备提权相关动作（按实际策略与 SCP 评估）
for act in iam:PassRole iam:AttachRolePolicy iam:PutRolePolicy iam:CreateAccessKey sts:AssumeRole iam:UpdateAssumeRolePolicy; do
  AWS_PAGER="" aws iam simulate-principal-policy --policy-source-arn <PRINCIPAL_ARN> --action-names "$act" --profile <PROFILE> --output json \
    | jq -r --arg a "$act" '.EvaluationResults[] | "\($a)\t\(.EvalActionName)\t\(.EvalDecision)\t\(.EvalDecisionDetails // "")"'
done

# 4) AWS 审计：AssumeRole 与策略/信任变更事件（近窗口，按 eventName 过滤）
AWS_PAGER="" aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> --max-results 50 \
  --lookup-attributes AttributeKey=EventName,AttributeValue=AssumeRole \
  --query 'Events[*].[EventTime,EventName,Username,CloudTrailEvent]' --output json \
  | jq -r '.[] | "\(.[0])\t\(.[1])\t\(.[2])\t\(.[3] | fromjson | [.userIdentity.type,.userIdentity.arn,.sourceIPAddress,.requestParameters.roleArn // "-",.requestParameters.roleSessionName // "-"] | @tsv)"' 2>/dev/null | head -30
for ev in UpdateAssumeRolePolicy AttachUserPolicy AttachRolePolicy PutUserPolicy PutRolePolicy CreateAccessKey PassRole; do
  AWS_PAGER="" aws cloudtrail lookup-events --profile <PROFILE> --region <REGION> --max-results 20 \
    --lookup-attributes AttributeKey=EventName,AttributeValue="$ev" \
    --query 'Events[*].[EventTime,EventName,Username]' --output table 2>/dev/null
done

# 5) Access Analyzer 外部可访问发现（如已启用）
for a in $(AWS_PAGER="" aws accessanalyzer list-analyzers --profile <PROFILE> --region <REGION> --query 'analyzers[].arn' --output text 2>/dev/null); do
  AWS_PAGER="" aws accessanalyzer list-findings --analyzer-arn "$a" --profile <PROFILE> --region <REGION> --query 'findings[*].[id,resourceType,status,principal]' --output table 2>/dev/null
done
```

```bash
# 6) Azure / GCP 只读对照方向（按现场工具与权限核对字段名）
az role assignment list --all --query '[].{Principal:principalId,Role:roleDefinitionName,Scope:scope}' -o tsv 2>/dev/null | head -40
az monitor activity-log list --offset 24h --query '[].{Time:eventTimestamp,Operation:operationName,Caller:caller,Resource:resourceId}' -o tsv 2>/dev/null | head -40
gcloud iam service-accounts get-iam-policy <SA_EMAIL> --project <PROJECT_ID> --format=json 2>/dev/null
gcloud logging read 'protoPayload.methodName~"setIamPolicy|generateAccessToken|impersonate"' --limit 30 --format='value(timestamp,protoPayload.authenticationInfo.principalEmail,protoPayload.methodName,protoPayload.resourceName)' 2>/dev/null
```

参数就地说明：`get-account-authorization-details` 一次性拉取账户 IAM 配置供本地 `jq` 只读分析；`simulate-principal-policy --policy-source-arn --action-names` 评估主体当前策略决策；`lookup-events --lookup-attributes AttributeKey=EventName` 按事件名检索近窗口（通常 90 天）；`accessanalyzer list-findings` 列出外部可访问发现；`az role assignment list`/`az monitor activity-log list`/`gcloud logging read` 为对应云的只读方向与筛选表达式。

## 预期输出或字段样例

- 信任策略合成样例（高风险形态，仅文档账号占位）：

```json
{"Statement":[{"Effect":"Allow","Principal":{"AWS":"arn:aws:iam::<OTHER_ACCOUNT_ID>:root"},"Action":"sts:AssumeRole"}]}
```

无 `Condition`（如 `aws:PrincipalArn`/`ExternalId`/`aws:SourceAccount`）约束的外部账号信任需人工核对授权来源。
- 策略模拟合成输出：`iam:PassRole  allowed`、`iam:AttachRolePolicy  implicitDeny`；`allowed` 表示当前策略允许该动作，仍需结合资源 ARN、权限边界与 SCP 判断是否可实际提权。
- CloudTrail 事件合成样例（JSON 字段节选）：

```json
{"eventTime":"2026-12-24T08:30:00Z","eventSource":"sts.amazonaws.com","eventName":"AssumeRole","awsRegion":"<REGION>","sourceIPAddress":"203.0.113.40","userIdentity":{"type":"AssumedRole","arn":"arn:aws:sts::<ACCOUNT_ID>:assumed-role/<ROLE_NAME>/<SESSION>"},"requestParameters":{"roleArn":"arn:aws:iam::<ACCOUNT_ID>:role/<TARGET_ROLE>","roleSessionName":"<SESSION>"},"eventID":"<EVENT_ID>"}
```

- Access Analyzer 发现：`resourceType: AWS::IAM::Role`、`status: ACTIVE`、`principal: arn:aws:iam::<OTHER_ACCOUNT_ID>:root` 表示外部主体可访问，需核对是否为预期协作。

## 失败或空结果判据

- `Unable to locate credentials`/`The config profile (<PROFILE>) could not be found`：未配置凭据或 profile 错误；检查既有配置，不写入密钥。
- `ExpiredToken`/`InvalidClientTokenId`：会话过期或密钥无效，重新获取授权会话。
- `AccessDenied`/`UnauthorizedOperation`：主体缺少只读权限或受 SCP/RCP 拒绝；记录命令与资源，按授权申请只读权限。
- `simulate-principal-policy` 输出 `implicitDeny`：当前策略不允许该动作；不等于主体无法被后续授权，也不覆盖资源策略或 SCP 的全部效果。
- `lookup-events` 为空：时间窗外、区域选择错误或该事件名未发生；CloudTrail `LookupEvents` 仅覆盖有限窗口（通常 90 天），历史需查日志桶或 CloudWatch Logs/Athena；空结果不等于未发生。
- `accessanalyzer list-analyzers` 为空：未启用 Access Analyzer；不代表无跨账号信任。
- Azure/GCP 命令报错或无输出：工具未登录、订阅/项目 ID 错误或权限不足；按现场环境核对，不把单云结果外推到全部云。

## 对应事件与日志字段

- AWS CloudTrail 通用字段：`eventVersion`、`eventID`、`eventTime`、`eventSource`（`iam.amazonaws.com`、`sts.amazonaws.com`、`access-analyzer.amazonaws.com`）、`eventName`、`awsRegion`、`sourceIPAddress`、`userAgent`、`userIdentity.type/arn/accountId/principalId/sessionContext`、`requestParameters`、`responseElements`、`errorCode`、`readOnly`、`eventCategory`。
- 关注事件：`AssumeRole`、`AssumeRoleWithSAML`/`AssumeRoleWithWebIdentity`、`UpdateAssumeRolePolicy`、`CreateRole`、`AttachUserPolicy`/`AttachRolePolicy`/`AttachGroupPolicy`、`PutUserPolicy`/`PutRolePolicy`、`CreateAccessKey`、`CreatePolicyVersion`/`SetDefaultPolicyVersion`、`TagRole`/`UntagRole`（条件键变更）、`PassRole` 相关调用（由使用服务记录于其 `eventSource`）。
- 日志位置占位：`s3://<BUCKET>/AWSLogs/<ACCOUNT_ID>/CloudTrail/<REGION>/<YYYY>/<MM>/<DD>/`、CloudWatch Logs 组 `<LOG_GROUP>`、`<LOG_PATH>`（离线导出副本）。
- Azure：Activity Log `operationName`（如 `Microsoft.Authorization/roleAssignments/write`）、`caller`、`resourceId`、`properties`；Entra 审核日志中的角色/应用授权变更见 B-AUDIT-13。
- GCP：Cloud Audit Logs `protoPayload.methodName`（如 `SetIamPolicy`、`google.iam.admin.v1.CreateServiceAccountKey`、`iam.serviceAccounts.actAs` 相关模拟）、`authenticationInfo.principalEmail`、`resourceName`、`status`；字段写卡时按版本核对。

## 检测规则方向与误报对照

- 规则方向：
  - 配置漂移：角色信任策略新增外部账号或 `Principal:"*"` 且无 `Condition`；策略文档出现 `Action:"*"`/`Resource:"*"` 或 `iam:PassRole` 配合宽松资源；主体缺少权限边界或新增高权限托管策略。
  - 模拟与路径核对：对关键主体模拟 `iam:PassRole`、`iam:AttachRolePolicy`、`iam:PutRolePolicy`、`iam:CreateAccessKey`、`sts:AssumeRole`，把 `allowed` 组合成提权路径清单并定期复核。
  - 审计异常：非批准主体/非维护时段 `AssumeRole` 到高权限角色、跨账号 `AssumeRole` 来源 IP 与 User-Agent 偏离基线；短时间连续 `UpdateAssumeRolePolicy` → `AssumeRole` → `Attach*Policy`/`CreateAccessKey`。
  - 跨云对照：Azure 新角色分配与跨租户主体、GCP `setIamPolicy`/服务账号模拟，按主体与时间窗与云审计日志对齐。
- 误报来源：CI/CD 流水线与 IaC（Terraform/CloudFormation）按计划更新策略与角色；组织级委托管理员、SSO/身份联合与灾备切换的合法跨账号 AssumeRole；安全审计工具调用策略模拟；新服务上线期间的角色创建。
- 调优：维护批准跨账号信任清单（含 `ExternalId`/`aws:PrincipalArn` 条件）、角色敏感度分级与运维窗口；先按「相对基线的信任策略变更」告警，再结合 `AssumeRole` 审计确认实际使用；策略模拟结果定期与 `Access Analyzer` 发现交叉核对；字段与事件名在目标云与 CLI 版本抽样复核。

## 来源与许可

- 来源：AWS CLI Command Reference v2（<https://awscli.amazonaws.com/v2/documentation/api/latest/reference/>）；AWS IAM User Guide（策略模拟、角色信任、Access Analyzer，<https://docs.aws.amazon.com/IAM/latest/UserGuide/>）；AWS CloudTrail User Guide（<https://docs.aws.amazon.com/awscloudtrail/latest/userguide/>）；Azure RBAC 与 Activity Log 文档、GCP IAM 与 Cloud Audit Logs 文档（<https://learn.microsoft.com/>、<https://cloud.google.com/iam/docs>）；MITRE ATT&CK T1078.004、T1098、T1550（<https://attack.mitre.org/>）。
- 版本：按 2024–2026 年公开文档整理；`LookupEvents` 窗口、Access Analyzer 资源类型与跨云字段随服务更新变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读命令，MIT 许可；云厂商文档按各自发布者许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名，未复制原文。
- 适用条件：仅用于本人管理或已获书面授权的云账户只读安全检查；不输出真实账户 ID、ARN、Bucket、密钥与生产事件明文；不修改 IAM、信任策略、组织 SCP 或日志配置。

## 证据状态

文档核对。命令、字段与检测方向依据云厂商官方文档整理，未在真实 AWS/Azure/GCP 账户或靶场执行，示例为合成值；写自动规则前需在目标账户权限、区域与 CLI 版本上复核。
