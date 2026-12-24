# 云 CLI 凭据缓存检测验证

适用系统与版本：Windows 10/11、Windows Server 2019+、macOS 12+、Linux（systemd 发行版）；AWS CLI v2、Azure CLI 2.x（MSAL 缓存）、Google Cloud SDK/gcloud、aliyun CLI、tccli、kubectl、Docker CLI、Terraform；Sysmon 11+（Windows）或 auditd/文件审计（Linux） ｜ 权限与前提：本机枚举凭据文件元数据需当前用户权限，读取其他用户主目录需管理员/root；审计与进程日志查询在 Windows 需管理员，Linux 需 root/audit 组；云侧审计查询需对应只读权限（CloudTrail LookupEvents/Athena、Azure Monitor Reader、GCP Logging Viewer）；本卡只读，不输出凭据内容 ｜ 完整命令：见下节，覆盖本机 CLI 配置与缓存文件清单（不读内容）、环境变量名检查、进程/命令行与文件访问遥测、AWS CloudTrail/Athena、Azure Activity Log/Entra 登录、GCP Audit Logs 查询示例 ｜ 预期输出或字段样例：`~/.aws/credentials`、`~/.azure/msal_token_cache.json`、`~/.config/gcloud/application_default_credentials.json`、`~/.kube/config`、`~/.docker/config.json`；CloudTrail `eventSource`/`eventName`/`userIdentity.accessKeyId`/`sourceIPAddress`/`userAgent`；Azure `callerIpAddress`/`operationName`/sign-in `IPAddress`/`AppId`；GCP `protoPayload.authenticationInfo.principalEmail`/`requestMetadata.callerIp` ｜ 失败或空结果判据：CLI 未安装则无本地文件；缓存路径随版本/平台不同；审计日志未启用或保留期过期；CloudTrail 未覆盖全部区域或仅管理事件；数据访问日志（GCP）默认关闭；本地进程日志可能未开启或未捕获命令行；时间窗需统一 UTC；空结果不代表未使用凭据 ｜ 对应事件与日志字段：本机 Windows Security 4688/4656/4663、Sysmon 1/3/11/22/23；Linux auditd `EXECVE`/`SYSCALL`/`GLOBAL`；云侧 CloudTrail 记录、Azure Activity Log、Entra SigninLogs、GCP Cloud Audit Logs；日志路径 `<LOG_PATH>` 与云日志表 `<CLOUDTRAIL_TABLE>` ｜ 来源与许可：AWS CLI/CloudTrail 文档、Microsoft Azure CLI/MSAL 与活动日志文档、Google Cloud ADC/Audit Logs 文档、Alibaba/Tencent CLI 配置文档、MITRE ATT&CK T1552.001/T1550.001/T1539/T1078.004；库内自写 MIT；取得 2026-12-24；仅用于授权主机与自有云租户 ｜ 证据状态：文档核对

## 适用系统与版本

- 本地凭据/配置常见位置（路径随 CLI 版本与平台变化，逐一核对）：
  - AWS：`~/.aws/credentials`、`~/.aws/config`（Windows 为 `%USERPROFILE%\.aws\`）；SSO 缓存位于 `~/.aws/sso/cache/`。
  - Azure CLI：`~/.azure/azureProfile.json`、`~/.azure/msal_token_cache.json`（新版 MSAL）、旧版 `~/.azure/accessTokens.json`；`az` 配置可被 `AZURE_CONFIG_DIR` 重定向。
  - Google Cloud：`~/.config/gcloud/credentials.db`、`access_tokens.db`、`application_default_credentials.json`、`legacy_credentials/`；由 `CLOUDSDK_CONFIG`/`GOOGLE_APPLICATION_CREDENTIALS` 影响。
  - 其他：`~/.kube/config`、`~/.docker/config.json`、`~/.aliyun/config.json`、`~/.tccli/`、`~/.terraform.d/`。
- 云审计覆盖范围不同：CloudTrail 默认记录管理事件，S3/对象数据事件需额外开启；Azure Activity Log 记录控制面操作，Entra 登录日志保留期随许可证；GCP Admin Activity 默认开启（约 400 天），Data Access 日志默认关闭需显式启用。
- 云 API 请求字段以各云事件模式为准：AWS `userIdentity`（`type`、`arn`、`accessKeyId`、`sessionContext`）、`sourceIPAddress`、`userAgent`、`eventName`、`eventSource`、`errorCode`；Azure `caller`、`callerIpAddress`、`operationName`、`resultType`、`category`；GCP `protoPayload.authenticationInfo.principalEmail`、`requestMetadata.callerIp`、`requestMetadata.userAgent`、`methodName`。

## 权限与前提

- 本机检查只列文件名、大小、时间、哈希（哈希用于完整性对比，避免输出内容）；不 `Get-Content`/`cat` 凭据文件，不打印环境变量值，只列变量名。
- 进程命令行（4688/Sysmon 1/auditd）可能包含 `--secret`、`--token` 或内联密钥，输出到证据前必须脱敏或只保留参数模式，不把原始命令行写入正式文档。
- 云侧查询需最小只读权限与授权范围：AWS `cloudtrail:LookupEvents`/Athena 查询，Azure `Microsoft.Insights/activityLogs/read` 或 Log Analytics，GCP `logging.logEntries.list`；不执行修改 IAM/密钥操作。
- 事件时间统一 UTC；本地与云侧时区差异、时钟偏差会造成关联失败。
- 占位符 `<ACCESS_KEY_ID>`、`<SOURCE_IP>`、`<USER>`、`<PRINCIPAL_EMAIL>`、`<APP_ID>`、`<START_UTC>`、`<END_UTC>`、`<CLOUDTRAIL_TABLE>`、`<LOG_PATH>` 按现场替换；不写真实密钥、账号、租户或 IP。

## 完整命令

```powershell
# 1) 本机云 CLI 凭据与配置清单（只列元数据与哈希，不输出内容）
$targets = @(
  "$env:USERPROFILE\.aws\credentials",
  "$env:USERPROFILE\.aws\config",
  "$env:USERPROFILE\.azure\azureProfile.json",
  "$env:USERPROFILE\.azure\msal_token_cache.json",
  "$env:USERPROFILE\.azure\accessTokens.json",
  "$env:USERPROFILE\.config\gcloud\credentials.db",
  "$env:USERPROFILE\.config\gcloud\access_tokens.db",
  "$env:USERPROFILE\.config\gcloud\application_default_credentials.json",
  "$env:USERPROFILE\.kube\config",
  "$env:USERPROFILE\.docker\config.json",
  "$env:USERPROFILE\.aliyun\config.json"
)
$targets | ForEach-Object {
  if (Test-Path -LiteralPath $_) {
    Get-Item -LiteralPath $_ | Select-Object FullName, Length, LastWriteTime,
      @{n='SHA256';e={(Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash}}
  }
}
# 环境变量只输出名称，不输出值
Get-ChildItem Env: | Where-Object { $_.Name -match '^(AWS_|AZURE_|GOOGLE_|CLOUDSDK_|GCLOUD_|KUBECONFIG|DOCKER_|ALIBABA_CLOUD_|TENCENTCLOUD_)' } |
  Select-Object -ExpandProperty Name | Sort-Object

# 2) 本机进程/命令行线索：云 CLI 与 SDK 调用（Windows；命令行可能含敏感参数，输出前脱敏）
$cliRx = '(aws|az|gcloud|gsutil|kubectl|helm|terraform|aliyun|tccli)(\.cmd|\.exe)?\s|boto3|azure\.identity|google\.cloud'
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=1} -MaxEvents 500 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match $cliRx } | Select-Object TimeCreated, Message
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4688} -MaxEvents 500 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match $cliRx } | Select-Object TimeCreated, Message

# 3) 本地凭据文件访问与网络连接（Sysmon 3/22/11/23；需配置对应事件）
$fileRx = '\.aws\\|\.azure\\|gcloud\\|\.kube\\config|\.docker\\config\.json|application_default_credentials'
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=11,23} -MaxEvents 500 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match $fileRx } | Select-Object TimeCreated, Id, Message
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=22} -MaxEvents 300 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'amazonaws\.com|microsoftonline\.com|login\.microsoft\.com|googleapis\.com|aliyuncs\.com|tencentcloudapi\.com' } |
  Select-Object TimeCreated, Message
# 元数据服务访问线索（169.254.169.254；需 Sysmon 3 网络事件）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=3} -MaxEvents 500 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match '169\.254\.169\.254|169\.254\.170\.2' } | Select-Object TimeCreated, Message

# 4) 云侧只读审计查询（在已安装 CLI 或云控制台对应查询界面执行）
# AWS CloudTrail 事件历史：按 AccessKey 或 IP 查（时间使用 UTC）
aws cloudtrail lookup-events --lookup-attributes AttributeKey=AccessKeyId,AttributeValue=<ACCESS_KEY_ID> --start-time <START_UTC> --end-time <END_UTC> --max-items 50
aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=ConsoleLogin --start-time <START_UTC> --end-time <END_UTC> --max-items 50
# Azure 活动日志（控制面）
az monitor activity-log list --start-time <START_UTC> --end-time <END_UTC> --max-events 100 --output table
# GCP 云审计日志
gcloud logging read 'timestamp>="<START_UTC>" AND timestamp<="<END_UTC>" AND protoPayload.authenticationInfo.principalEmail="<PRINCIPAL_EMAIL>"' --limit 50 --format=json
```

云日志查询示例（Athena/KQL/Logging 查询仅供参考，表名与字段随日志导出模式核对）：

```sql
-- AWS Athena（CloudTrail 表；时间为 UTC）
SELECT eventtime, eventsource, eventname, awsregion, sourceipaddress, useragent,
       useridentity.type AS identity_type, useridentity.arn AS identity_arn,
       useridentity.accesskeyid AS access_key_id, errorcode, requestid
FROM <CLOUDTRAIL_TABLE>
WHERE eventtime BETWEEN '<START_UTC>' AND '<END_UTC>'
  AND (useridentity.accesskeyid = '<ACCESS_KEY_ID>' OR sourceipaddress = '<SOURCE_IP>')
ORDER BY eventtime DESC
LIMIT 100;
```

```kusto
// Azure Monitor / Log Analytics：活动日志与 Entra 登录（表按工作区实际 schema 核对）
SigninLogs
| where TimeGenerated between (datetime(<START_UTC>) .. datetime(<END_UTC>))
| where UserPrincipalName == "<USER>" or AppId == "<APP_ID>"
| project TimeGenerated, UserPrincipalName, AppId, IPAddress, Location, ClientAppUsed, ResultType, ResourceDisplayName
```

## 预期输出或字段样例

合成样例（本机清单）：

```text
FullName      : C:\Users\<USER>\.aws\credentials
Length        : <BYTES>
LastWriteTime : 2026-12-23 22:00:00
SHA256        : <HASH>
```

合成样例（CloudTrail 记录字段，值均为占位）：

```json
{
  "eventTime": "2026-12-24T07:00:00Z",
  "eventSource": "secretsmanager.amazonaws.com",
  "eventName": "GetSecretValue",
  "awsRegion": "<REGION>",
  "sourceIPAddress": "<SOURCE_IP>",
  "userAgent": "aws-cli/2.x",
  "userIdentity": {
    "type": "AssumedRole",
    "arn": "arn:aws:sts::<ACCOUNT_ID>:assumed-role/<ROLE_NAME>/<SESSION>",
    "accessKeyId": "<ACCESS_KEY_ID>",
    "sessionContext": { "sessionIssuer": { "type": "Role", "arn": "arn:aws:iam::<ACCOUNT_ID>:role/<ROLE_NAME>" } }
  },
  "errorCode": null
}
```

- 判据关注：同一 `accessKeyId`/会话在短时间内从非基线 IP、异常 `userAgent`（非 CLI/SDK/控制台版本）调用枚举/提权/取密 API（`GetCallerIdentity` 仅作身份确认，是否记录以 CloudTrail 配置与区域为准）；`CreateAccessKey`、`AttachUserPolicy`、`PutUserPolicy`、`GetSecretValue`、`ListSecrets`、`AssumeRole`、`ConsoleLogin`、批量 `Describe*`/`List*`。
- Azure/GCP 侧重：非基线 IP/客户端/应用访问密钥、服务主体登录、权限授予、密钥创建、存储/日志桶访问；GCP 还需确认 Data Access 日志已开启，否则看不到对象读取。
- 本机侧：进程命令行使用云 CLI + 访问凭据文件 + 异常目标参数/外连；文件创建 `.zip`/临时副本；短时间内多个云 CLI 执行。

## 失败或空结果判据

- 本机目标文件不存在：CLI 未安装、未登录、使用自定义配置目录（`AWS_CONFIG_FILE`/`AZURE_CONFIG_DIR`/`CLOUDSDK_CONFIG`）、或使用实例角色/托管身份（无本地静态文件）；核对环境变量名并记录。
- 本机事件为空：Security 4688 命令行未启用、Sysmon 未安装/过滤、非管理员；Linux 未配置 auditd/execve 审计；记录遥测缺口。
- 云日志为空：先确认日志启用与保留期（CloudTrail trail 是否多区域/组织级、S3 是否可查；Azure 诊断设置/保留；GCP Data Access 默认关闭；Entra 许可证保留期）。空结果可能是未启用或已过期，而不是未发生。
- `aws cloudtrail lookup-events` 仅返回最近 90 天事件历史，更早需查 S3/Athena；Athena 分区/时区错误会漏查。
- STS 调用（如 `GetCallerIdentity`）是否记录、字段形态与全局服务区域以 CloudTrail 文档和实际记录核对。
- 时间不匹配：统一 UTC，核对本机时区、日志时间格式与延迟（云日志有分钟级延迟）。

## 对应事件与日志字段

- 本机 Windows：Security 4688（进程创建，命令行需策略）、4656/4663（文件访问，需 SACL）；Sysmon 1（进程）、3（网络连接，`DestinationIp`/`DestinationPort`）、11（文件创建）、22（DNS）、23/26（删除）。
- 本机 Linux：auditd `SYSCALL`/`EXECVE`/`PATH`/`PROCTITLE`（需规则覆盖 `execve` 与凭据路径）、`journald`/shell 历史（磁盘产物，非自动审计）。
- AWS CloudTrail：`eventVersion`、`eventTime`、`eventSource`、`eventName`、`awsRegion`、`sourceIPAddress`、`userAgent`、`userIdentity`（`type`、`arn`、`accountId`、`accessKeyId`、`sessionContext`）、`requestParameters`、`responseElements`、`errorCode`、`errorMessage`、`eventID`。
- Azure：Activity Log `operationName`、`category`、`caller`、`callerIpAddress`、`resourceId`、`resultType`、`properties`；Entra `SigninLogs`（`UserPrincipalName`、`AppId`、`IPAddress`、`ClientAppUsed`、`ResultType`、`ConditionalAccessStatus`）。
- GCP Cloud Audit Logs：`protoPayload.@type`、`protoPayload.serviceName`、`protoPayload.methodName`、`protoPayload.authenticationInfo.principalEmail`、`protoPayload.requestMetadata.callerIp`、`protoPayload.requestMetadata.userAgent`、`protoPayload.status`、`resource.type`。
- 日志路径占位符：`<LOG_PATH>` 指向本机事件日志与导出的云日志文件；云表 `<CLOUDTRAIL_TABLE>` 按 Athena 数据库命名。

## 检测规则方向与误报对照

- 规则方向：
  - 本地：未知/临时目录进程执行云 CLI 或 SDK，读取/复制云凭据配置并伴随访问云 API 域名或元数据服务；凭据文件被非 CLI 进程访问/打包；命令行含 `--profile` 指向非基线账户/角色。
  - 云侧：同一凭据/角色短时间从多地/多 User-Agent 调用；控制台登录后紧接着创建访问密钥或附加管理员策略；`GetSecretValue`/`ListSecrets` 异常批量；禁用/删除 CloudTrail/GuardDuty/日志桶等防御规避 API。
  - 关联：本机进程时间、文件访问、DNS/网络与云侧 `eventTime`/`sourceIPAddress`/`accessKeyId` 串联；注意 NAT/代理可能使多个主机共享出口 IP。
- 误报来源：CI/CD Runner、Terraform/Pulumi 自动化、开发者本机 SDK、SSO 登录与短期令牌刷新、管理员脚本、监控/成本工具、多云管理平台、实例角色正常调用。
- 调优：建立各工作负载的凭证/角色/IP/User-Agent 基线；对假定角色（AssumedRole）区分会话发起者；将短期令牌与设备/用户登录关联；对只读查询先分级，重点告警凭据创建、权限授予、批量取密、日志关闭；本机侧对批准的自动化路径与签名工具白名单，命令行输出脱敏后留存。

## 来源与许可

- AWS：AWS CLI 配置文件文档（<https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-files.html>）、CloudTrail 记录内容（<https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference-record-contents.html>）、`lookup-events` 文档。
- Microsoft：Azure CLI 与 MSAL 缓存文档（<https://learn.microsoft.com/en-us/cli/azure/msal-based-azure-cli>）、Azure Monitor 活动日志文档、Entra ID 登录日志文档。
- Google Cloud：应用默认凭据（<https://cloud.google.com/docs/authentication/application-default-credentials>）、Cloud Audit Logs（<https://cloud.google.com/logging/docs/audit>）。
- MITRE ATT&CK：T1552.001 Credentials In Files、T1550.001 Application Access Token、T1539 Steal Web Session Cookie、T1078.004 Cloud Accounts（<https://attack.mitre.org/>）。
- 版本与取得时间：按 2024–2026 年公开文档整理，取得 2026-12-24；CLI 路径、日志字段与查询语法以目标 CLI/云平台版本核对。
- 许可：本卡为库内自写中文说明与命令，MIT 许可；各云厂商文档按各自许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名。
- 适用条件：仅只读本地检查与自有云租户只读审计查询；不导出凭据，不修改 IAM/日志配置。

## 证据状态

- 文档核对：本机命令、路径、云日志字段与查询语法按官方文档整理，未在真实主机、云租户或靶场执行，未采集实际凭据访问或云审计事件；示例为合成值。
