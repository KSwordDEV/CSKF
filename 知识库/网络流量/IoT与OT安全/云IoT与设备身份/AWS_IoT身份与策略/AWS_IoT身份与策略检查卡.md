# AWS IoT Core 设备身份与策略检查卡

适用系统与版本：AWS IoT Core（AWS CLI v2 2.x、`jq` 1.6+；X.509 设备证书、JITP、Thing/Thing Group、IoT 策略）｜ 权限与前提：只读审计权限 `iot:ListThings`、`iot:ListThingGroups`、`iot:ListThingPrincipals`、`iot:ListAttachedPolicies`、`iot:ListPolicies`、`iot:ListPrincipalPolicies`、`iot:GetPolicy`、`iot:GetPolicyVersion`、`iot:DescribeCertificate`、`iot:ListCertificates`、`iot:DescribeThing`、`iot:GetThingShadow`、`logs:FilterLogEvents`、`logs:DescribeLogGroups`；仅对授权 AWS 账户与区域只读查询，不调用 `Attach*`/`Detach*`/`Update*`/`Create*`/`Delete*` ｜ 完整命令：`aws iot list-things`、`aws iot list-principal-policies`、`aws iot get-policy-version`、`aws iot describe-certificate`、`aws logs filter-log-events`（见下文完整命令块）｜ 预期输出或字段样例：`thingName`、`certificateId`、`certificateStatus`、`policyName`、`policyDocument`、`principal`、`thingGroupName`；CloudWatch `AWSIotLogsV2` 中 `eventType`、`clientId`、`thingId`、`topicName`、`status`、`reason`、`sourceIp` ｜ 失败或空结果判据：`AccessDeniedException` 为权限不足或区域错误；`ResourceNotFoundException` 为对象不存在/跨账户；空 `things`/`policies` 列表表示该区域无资源或筛选条件过窄；`AWSIotLogsV2` 无日志需先核对 IoT 日志角色与日志级别设置，空结果不能推断「从未连接」｜ 对应事件与日志字段：AWS IoT Core 日志 `Connect`/`ConnectAuth`/`Publish`/`PublishAuth`/`Subscribe`/`Disconnect`/`ThingGroup` 事件，`eventType`、`status`、`reason`、`clientId`、`thingId`、`principalId`、`topicName`、`sourceIp`、`protocol`、`policyName`；日志路径 `AWSIotLogsV2` 或 `<LOG_PATH>`，事件号 `<EVENT_ID>`（云端日志无 Windows 事件号，仅占位）｜ 来源与许可：AWS IoT Core 官方文档《X.509 client certificates》《Just-in-time provisioning (JITP)》《IoT policy variables》《Thing groups》《CloudWatch Logs for AWS IoT》，取得时间 2026-12-24；AWS 文档 CC BY 4.0，项目补写 MIT；仅用于授权账户只读核对 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-008`。策略与事件字段拆解见 [策略配置与事件映射.md](策略配置与事件映射.md)，设备证书生命周期基线见 [../设备证书生命周期.md](../设备证书生命周期.md)。

## 适用系统与版本

- AWS IoT Core 使用 X.509 客户端证书作为设备主身份，证书经 AWS IoT 或私有 CA 签发后通过 `iot:AttachThingPrincipal` 关联 Thing；JITP 依赖 CA 证书注册与设备预置模板（provisioning template），在设备首次连接时自动创建 Thing/证书/策略附加关系。具体 API 字段以当前 AWS CLI v2 与区域服务版本为准。
- 策略变量 `iot:Connection.Thing.*`（如 `iot:Connection.Thing.ThingName`、`iot:Connection.Thing.ThingTypeName`、`iot:Connection.Thing.Attributes.<attributeName>`、`iot:Connection.Thing.IsAttached`）只在证书/主体连接时**已附加 Thing** 的情况下解析；未附加 Thing 时这些变量不可用，条件求值为 false。这是最小权限基线的关键前提。
- Thing Group 用于批量附加策略与批量部署（Job）；策略可附加到 Thing Group 或直接附加到证书主体，二者是并集关系。核对权限时不能只看证书直连策略。
- 日志级别由 `aws iot set-log-level` 与 IoT 角色日志角色决定；`AWSIotLogsV2` 与旧版 `AWSIotLogs` 字段结构存在差异，写卡时核对当前账户日志组。

## 权限与前提

- 建议以只读审计角色执行，凭据来自 CLI profile、环境或 SSO 会话（`--profile <PROFILE>`），不写入命令行或正式文档。
- 占位符：`<PROFILE>`、`<REGION>`、`<THING_NAME>`、`<THING_GROUP>`、`<CERT_ID>`、`<POLICY_NAME>`、`<PRINCIPAL_ARN>`、`<TOPIC_FILTER>`、`<LOG_GROUP>`、`<LOG_PATH>`、`<EVENT_ID>`。
- 只读边界：不调用 `AttachPolicy`/`DetachPolicy`/`AttachThingPrincipal`/`UpdateCertificate`/`SetLogLevel`/`CreatePolicy`，不下载或导出私钥，不修改设备影子或发布 MQTT 消息。
- 示例账户、证书 ID、Thing 名与 IP 均为合成值或 RFC 5737 文档网段（`192.0.2.0/24`），不写真实设备证书ARN、真实账户 ID 或真实凭据。

## 完整命令

```bash
# 0) 身份与区域核对（只读）
aws --version
AWS_PAGER="" aws sts get-caller-identity --profile <PROFILE> --output json
AWS_PAGER="" aws iot describe-endpoint --profile <PROFILE> --region <REGION> \
  --endpoint-type iot:Data-ATS --query 'endpointAddress' --output text

# 1) 盘点 Things、Thing Groups 与成员关系（分页遍历）
AWS_PAGER="" aws iot list-things --profile <PROFILE> --region <REGION> \
  --query 'things[*].[thingName,thingTypeName,attributes,version]' --output json
AWS_PAGER="" aws iot list-thing-groups --profile <PROFILE> --region <REGION> \
  --query 'thingGroups[*].[groupName,thingGroupArn,parentGroupNames]' --output json
AWS_PAGER="" aws iot list-things-in-thing-group --thing-group-name <THING_GROUP> \
  --profile <PROFILE> --region <REGION> --query 'things[*]' --output text
AWS_PAGER="" aws iot describe-thing --thing-name <THING_NAME> \
  --profile <PROFILE> --region <REGION> --query '{Name:thingName,Attributes:attributes,TypeDef:thingTypeName,Version:version}'

# 2) 核对设备主体与证书状态（ACTIVE / INACTIVE / PENDING_TRANSFER / REVOKED / EXPIRED / REGISTER_INACTIVE）
AWS_PAGER="" aws iot list-thing-principals --thing-name <THING_NAME> \
  --profile <PROFILE> --region <REGION> --query 'principals[*]' --output text
AWS_PAGER="" aws iot describe-certificate --certificate-id <CERT_ID> \
  --profile <PROFILE> --region <REGION> \
  --query 'certificateDescription.{Status:status,ThingName:thingName,Created:creationDate,AutoRegistrationStatus:autoRegistrationStatus,PreviousAutoRegistration:previousAutoRegistrationStatus,Validity:validity,CertificateArn:certificateArn}'
AWS_PAGER="" aws iot list-certificates --profile <PROFILE> --region <REGION> \
  --query 'certificates[*].[certificateId,status,creationDate]' --output table
```

参数就地说明：`--endpoint-type iot:Data-ATS` 取 Amazon Trust Services 数据端点；`--query` 用 JMESPath 精简输出，不改动远端；`--region` 固定 IoT Core 资产所在区域，避免跨区域返回空列表。

```bash
# 3) 最小权限基线：枚举主体直连策略与 Thing Group 策略并输出策略文档
AWS_PAGER="" aws iot list-principal-policies --principal <PRINCIPAL_ARN> \
  --profile <PROFILE> --region <REGION> --query 'policies[*].[policyName,policyArn]' --output table
AWS_PAGER="" aws iot list-attached-policies --target <THING_GROUP_ARN> \
  --profile <PROFILE> --region <REGION> --query 'policies[*].[policyName,policyArn]' --output table
AWS_PAGER="" aws iot get-policy --policy-name <POLICY_NAME> \
  --profile <PROFILE> --region <REGION> --query 'policy.{Name:policyName,DefaultVersionId:defaultVersionId}'
AWS_PAGER="" aws iot get-policy-version --policy-name <POLICY_NAME> --version-id <VERSION_ID> \
  --profile <PROFILE> --region <REGION> --query 'policyVersion.document' --output json

# 4) 批量筛查过宽策略：Action/Resource 含 "*" 或缺少 iot:Connection.Thing.* 条件
for name in $(AWS_PAGER="" aws iot list-policies --profile <PROFILE> --region <REGION> \
  --query 'policies[].policyName' --output text); do
  ver=$(AWS_PAGER="" aws iot get-policy --policy-name "$name" --profile <PROFILE> --region <REGION> \
    --query 'policy.defaultVersionId' --output text)
  AWS_PAGER="" aws iot get-policy-version --policy-name "$name" --version-id "$ver" \
    --profile <PROFILE> --region <REGION> --query 'policyVersion.document' --output json \
  | jq -r --arg name "$name" '
      [ .Statement[]?
        | (.Action | if type=="string" then [.] else . end) as $act
        | (.Resource | if type=="string" then [.] else . end) as $res
        | select(($act | any(. == "iot:*" or . == "*")) or ($res | any(. == "*")))
      ] as $wide
      | (tostring | test("iot:Connection\\.Thing\\.")) as $hasThingVar
      | "\($name)\twide=\($wide|length)\tthingVar=\($hasThingVar)"' 2>/dev/null
done | tee <LOG_PATH>

# 5) JITP 预置模板与可自动注册 CA 核对（只读）
AWS_PAGER="" aws iot list-ca-certificates --profile <PROFILE> --region <REGION> \
  --query 'certificates[*].[certificateId,status,creationDate]' --output table
AWS_PAGER="" aws iot describe-ca-certificate --certificate-id <CA_CERT_ID> \
  --profile <PROFILE> --region <REGION> \
  --query 'certificateDescription.{Status:status,AutoRegistrationStatus:autoRegistrationStatus,RegistrationConfig:registrationConfig}'
AWS_PAGER="" aws iot get-provisioning-template --template-name <TEMPLATE_NAME> \
  --profile <PROFILE> --region <REGION> --query 'templateBody' --output json 2>&1
```

参数就地说明：`--target` 可接 Thing Group ARN 或主体 ARN；`get-provisioning-template` 返回 JITP 模板正文，只含占位符与策略名，不含设备私钥；`jq` 的 `tostring | test(...)` 仅做文本筛查，正式判定需人工阅读策略 JSON 的 `Condition`。

```bash
# 6) ConnectAuth / Publish 等云端日志核对（按时间窗筛选，导出留档）
AWS_PAGER="" aws logs describe-log-groups --profile <PROFILE> --region <REGION> \
  --log-group-name-prefix AWSIotLogs --query 'logGroups[*].[logGroupName,retentionInDays,storedBytes]' --output table
AWS_PAGER="" aws logs filter-log-events --profile <PROFILE> --region <REGION> \
  --log-group-name <LOG_GROUP> --start-time <START_EPOCH_MS> --end-time <END_EPOCH_MS> \
  --filter-pattern '{ $.eventType = "ConnectAuth" || $.eventType = "Publish" || $.eventType = "Connect" }' \
  --max-items 100 --output json > <LOG_PATH>
jq -r '.events[] | .message | fromjson | [.timestamp,.eventType,.status,.reason,.clientId,.thingId,.principalId,.topicName,.sourceIp] | @tsv' <LOG_PATH>
```

参数就地说明：`--filter-pattern` 使用 CloudWatch Logs JSON 模式匹配，仅筛 `ConnectAuth`/`Connect`/`Publish`；`--start-time`/`--end-time` 为 Unix 毫秒时间戳；输出重定向到 `<LOG_PATH>` 保留原始日志，解析结果不覆盖原始文件。日志投递与留存需事先启用 IoT logging 角色，否则此步为空。

## 预期输出或字段样例

`aws iot describe-certificate` 合成样例（不含真实 ARN/证书内容）：

```json
{
  "certificateDescription": {
    "status": "ACTIVE",
    "thingName": "<THING_NAME>",
    "creationDate": "2026-12-20T00:00:00.000Z",
    "autoRegistrationStatus": "DISABLED",
    "validity": { "notBefore": "2026-12-20T00:00:00Z", "notAfter": "2027-12-20T00:00:00Z" }
  }
}
```

策略文档合成样例（最小权限方向，主题按 ThingName 限定，`iot:Connection.Thing.IsAttached` 要求主体已附加 Thing）：

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["iot:Connect", "iot:Publish", "iot:Subscribe", "iot:Receive"],
      "Resource": [
        "arn:aws:iot:<REGION>:<ACCOUNT_ID>:client/${iot:Connection.Thing.ThingName}",
        "arn:aws:iot:<REGION>:<ACCOUNT_ID>:topic/device/${iot:Connection.Thing.ThingName}/*",
        "arn:aws:iot:<REGION>:<ACCOUNT_ID>:topicfilter/device/${iot:Connection.Thing.ThingName}/*"
      ],
      "Condition": { "Bool": { "iot:Connection.Thing.IsAttached": "true" } }
    }
  ]
}
```

CloudWatch `AWSIotLogsV2` 合成字段样例：`timestamp=2026-12-24T10:00:00.000Z, eventType=ConnectAuth, status=ALLOW, reason=ALLOWED, clientId=<THING_NAME>, thingId=<THING_NAME>, principalId=<CERT_ID>, sourceIp=192.0.2.45, protocol=MQTT`；拒绝样例：`eventType=PublishAuth, status=DENY, reason=NOT_AUTHORIZED, topicName=device/<OTHER_THING>/telemetry`。`ConnectAuth` 的 `status`/`reason` 具体枚举值依服务日志版本核对。

## 失败或空结果判据

- `AccessDeniedException` / `UnauthorizedOperation`：审计角色缺少对应 `iot:*` 或 `logs:*` 权限，或 SCP/区域未启用；核对权限后重试，不把空输出判定为「无设备」。
- `ResourceNotFoundException`：Thing、证书、策略或日志组不存在，或写错 `--region`/账户；先用 `list-*` 获取精确名称与 ARN。
- `InvalidRequestException` 含 `principal` 格式提示：`--principal` 需使用证书 ARN 而非 `certificateId`；先从 `describe-certificate` 取 `certificateArn`。
- `list-principal-policies` 或 `list-attached-policies` 返回空：该主体/Thing Group 未直连任何策略，但可能通过其他 Thing Group 继承权限；需递归列出所属 Thing Group 并逐一核对。
- `AWSIotLogsV2` 不存在或 `events` 为 0：确认 `aws iot get-logging-options` 的日志级别与角色配置、日志组留存期、时间窗时区（毫秒 UTC）；日志未开启时不能用空结果证明无异常连接。
- 策略中写了 `iot:Connection.Thing.*` 却仍出现 `NOT_AUTHORIZED`：常见原因是证书未附加 Thing、`IsAttached` 为 false 或 ThingName 与主题路径不一致；需先核对 `describe-certificate` 的 `thingName` 字段。
- JITP 模板 `get-provisioning-template` 报不存在：该 CA 未启用 JITP 或使用了旧版即时注册配置，按 `describe-ca-certificate` 的 `registrationConfig` 判断。

## 对应事件与日志字段

| 数据源 | 关键事件/字段 | 蓝队用途与前提 |
| --- | --- | --- |
| AWS IoT Core logging（`<LOG_GROUP>`，常见 `AWSIotLogsV2`，导出留档 `<LOG_PATH>`） | `<EVENT_ID>`=`ConnectAuth`/`Connect`：`eventType`、`status`、`reason`、`clientId`、`thingId`、`principalId`、`sourceIp`、`protocol` | 识别非预期证书上线、异常来源网段、反复认证失败；需开启 IoT logging 与足够留存 |
| 同上 | `<EVENT_ID>`=`PublishAuth`/`Publish`/`SubscribeAuth`/`Subscribe`：`topicName`、`topicFilter`、`status`、`reason`、`clientId`、`thingId` | 核对越权主题发布/订阅与 `iot:Connection.Thing.*` 约束是否生效；载荷通常不在日志中 |
| 同上 | `<EVENT_ID>`=`Disconnect`、`ThingGroup`：断开原因、成员变更 | 关联频繁重连与批量策略下发；字段集合依服务版本核对 |
| AWS CloudTrail（`eventSource=iot.amazonaws.com`） | `eventName`（`AttachPolicy`、`DetachPolicy`、`AttachThingPrincipal`、`UpdateCertificate`、`CreatePolicyVersion`、`SetLoggingOptions`）、`userIdentity.arn`、`sourceIPAddress`、`requestParameters`、`errorCode` | 审计控制面身份与策略变更，区分设备数据面连接与控制台/API 操作；需开启 CloudTrail |
| IoT Registry（API 只读结果） | `certificateStatus`、`thingName`、`autoRegistrationStatus`、`policyDocument`、`thingGroupName` | 建立设备身份—证书—Thing—Thing Group—策略的基线映射，用于差集核对 |

蓝队基线方向（占位值，不含真实凭据）：每设备唯一 X.509 证书、`certificateStatus` 仅 ACTIVE 且 `autoRegistrationStatus` 明确受控；策略避免 `iot:*`/`Resource:"*"`，主题与 `clientId` 用 `iot:Connection.Thing.ThingName` 受限；CA 证书与 JITP 模板受审批与版本控制；`ConnectAuth` 拒绝突增、同一 `principalId` 跨 `sourceIp`/`clientId` 出现、非台账 Thing 上线作为告警方向。

## 来源与许可

- 来源：AWS IoT Core 官方文档《X.509 client certificates》（<https://docs.aws.amazon.com/iot/latest/developerguide/x509-client-certs.html>）、《Just-in-time provisioning (JITP)》（<https://docs.aws.amazon.com/iot/latest/developerguide/jit-provisioning.html>）、《IoT policy variables》（<https://docs.aws.amazon.com/iot/latest/developerguide/thing-policy-variables.html>）、《Thing groups》（<https://docs.aws.amazon.com/iot/latest/developerguide/thing-groups.html>）、《CloudWatch Logs for AWS IoT》（<https://docs.aws.amazon.com/iot/latest/developerguide/cloud-watch-logs.html>）、AWS CLI v2 Command Reference（`aws iot`、`aws logs`）。版本：AWS CLI v2 2.x，文档 2026-12-24 在线口径；取得时间：2026-12-24。
- 许可：AWS 文档按 CC BY 4.0 使用；本卡中文补写与命令组合为项目原创，MIT 许可；不复制 AWS 文档全文，不引用 `work/`。
- 适用条件：仅用于自有或已书面授权的 AWS 账户只读核对；不写真实账户 ID、证书 ARN、私钥或生产日志；策略字段与日志枚举以现场服务版本与 `--help` 为准。
- 证据状态：文档核对。未在 AWS 账户或隔离 IoT 靶场执行命令、未采集真实 CloudWatch 日志与退出码，所有样例均为合成值。

## 证据状态

证据状态：文档核对。仅对照 AWS IoT Core 官方文档与 CLI 参考设计只读命令与字段判据；未提供可授权靶场、目标版本与日志采集配置，未运行真实命令或采集原始输出，不得升级为实测级别。
