# 云 DLP 与对象存储审计

适用系统与版本：AWS Macie（Macie 2 API）敏感发现、AWS CloudTrail 管理/数据事件与 S3 对象存储访问审计；Google Cloud 敏感数据保护（Sensitive Data Protection / DLP）infoType 分类（2026-12 检索的官方文档口径）；不绑定具体 SDK 版本 ｜ 权限与前提：只读权限（Macie `ListFindings`/`GetFindings`、CloudTrail/Athena 查询、S3 `GetBucketPolicy`/`GetBucketAcl`/`GetBucketPolicyStatus`/`GetPublicAccessBlock`、GCP DLP `dlp.infoTypes.list` 等）；不下载对象正文、不修改桶策略、不调用真实导出数据接口 ｜ 完整命令：见 `## 完整命令`（AWS CLI 只读查询与 Athena CloudTrail 查询、GCP `gcloud dlp info-types list`、离线异常下载统计脚本） ｜ 预期输出或字段样例：敏感发现类型/严重度、公开或跨账号暴露桶、`GetObject` 高频下载与异常主体、桶策略变更事件、GCP infoType 匹配元数据 ｜ 失败或空结果判据：S3 对象级数据事件未开启时 CloudTrail 不记录 `GetObject`；CloudTrail `lookup-events` 只查管理事件历史，查数据事件需用 Lake/Athena；**不存在 `CreatePresignedObject` CloudTrail 事件**，预签名 URL 在客户端本地签名，只能通过后续 `GetObject`/`PutObject` 数据事件、S3 访问日志与签名主体关联核对；GCP DLP 权限/区域不符时 infoType 列表为空 ｜ 对应事件与日志字段：CloudTrail 事件名 `GetObject`（S3 数据事件）、`PutObject`、`PutBucketPolicy`、`DeleteBucketPolicy`、`PutBucketAcl`、`CreateClassificationJob` 等；`eventTime`、`eventSource`、`eventName`、`userIdentity`、`requestParameters`、`sourceIPAddress`、`userAgent`、`errorCode`；Macie finding 字段；S3 访问日志字段；GCP DLP `infoType` 名称与 finding 字段（写卡时核对） ｜ 来源与许可：AWS Macie/CloudTrail/S3 与 Google Cloud DLP 官方文档（2026-12 文档版）；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-122`，补充 [DSPM 发现机制与检测映射](../数据资产测绘/DSPM发现机制与检测映射.md) 的云上发现结果，并承接 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md) 的敏感标签与 [网安法与个保法审计](../检查卡/网安法与个保法审计.md) 的跨境/导出核对。文中对云 API 事件名做了文档口径纠偏（见下节），避免按不存在的 API 名建规则。

## 适用系统与版本

- **AWS**：
  - **Macie**：对 S3 桶做敏感数据发现，产出 finding（类型、严重度、受影响桶/对象、敏感类别统计等）；发现结果可经 EventBridge 推送，也可用 API 分页读取。
  - **CloudTrail**：管理事件记录控制面操作（如 `PutBucketPolicy`、`PutBucketAcl`、Macie 任务变更）；**S3 对象级数据事件**（`GetObject`、`PutObject`、`DeleteObject` 等）必须为对应桶/前缀显式开启数据事件记录，否则不会出现在事件历史中。
  - **预签名 URL 纠偏**：S3 预签名 URL 由持有凭证的客户端在本地用 SigV4 计算签名后生成，**没有 `CreatePresignedObject` 这样的 AWS API 操作，也没有同名 CloudTrail 事件**。可观测的是：
    1. 生成签名的代码/角色凭证使用痕迹（如 `GetObject` 前的 IAM 使用或应用日志，但不一定每次都能一一对应）；
    2. 拿到 URL 的一方实际访问时的 S3 服务器访问日志 / CloudTrail S3 数据事件 `GetObject`（需已开启数据事件；身份字段与签名主体关系按 AWS 文档核对）；
    3. 签名 URL 的有效期（`X-Amz-Expires`）与应用配置审计。
  - **S3 访问日志**：记录请求者、桶、对象键、操作、状态码、发送字节、请求时间、User-Agent 等；通常有延迟，适合补足未开启 CloudTrail 数据事件的对象或作为交叉验证。
- **Google Cloud Sensitive Data Protection（DLP）**：
  - 通过 `infoType` 检测器识别敏感信息类型（如 `EMAIL_ADDRESS`、`PHONE_NUMBER`、`CREDIT_CARD_NUMBER`、`PERSON_NAME`、`STREET_ADDRESS`、`PASSPORT`、`CHINA_RESIDENT_ID_NUMBER` 等，名称与可用地域/版本按 GCP 官方 `infoTypes` 列表核对，写卡时核对）。
  - 支持对结构化/非结构化内容做检查（inspect）、去标识（deidentify）与持久化配置文件（stored infoType、inspect template、deidentify template）；结果字段含 finding 的 `infoType`、`likelihood`、`location`（如 `ContentLocation`/`TableLocation`/`ByteRange`）与 `quote`（**可能含原始敏感片段，不得直接落普通日志/工单**）。
  - 与组织/项目层资产扫描、数据配置文件（data profile）结合形成云 DLP 基线。

## 检测映射表

| 观测面 | 事件/数据源与字段 | 检测逻辑（草稿） | 误报/盲区 |
| --- | --- | --- | --- |
| 敏感发现 | Macie finding（`type`、`severity`、`resourcesAffected.s3Bucket.name`、`resourcesAffected.s3Object.key`）；GCP DLP finding（`infoType.name`、`likelihood`、`location`、`resourceName`） | 新建 finding 按严重度/敏感类别推送；将 finding 与桶标签、分类分级台账关联 | 测试桶/样例数据触发；加密/压缩对象可能未扫描；`quote` 原文泄露风险 |
| 对象下载 | CloudTrail S3 数据事件 `GetObject`（已开启数据事件）；S3 访问日志 `operation=REST.GET.OBJECT` | 按主体/源 IP/桶/前缀统计 1 小时下载次数与 `bytes_sent`，对比 30 天 P99；关注非业务时段、新 User-Agent、异常源 IP | 未开启数据事件时无 CloudTrail 记录；S3 访问日志延迟/不完全；服务账号/备份/CDN 回源误报 |
| 桶策略/ACL 放宽 | CloudTrail 管理事件 `PutBucketPolicy`、`DeleteBucketPolicy`、`PutBucketAcl`、`PutPublicAccessBlock`、`DeletePublicAccessBlock` | 策略中出现 `Principal: "*"` 或跨账号/公开读，或公共访问阻断被关闭，且桶含敏感 finding/标签 | 合法的静态站点/CDN/跨账号日志投递；需结合变更单与桶用途白名单 |
| 预签名 URL 滥用线索 | 应用生成预签名 URL 日志（自定义事件，需埋点）+ 后续 `GetObject` 数据事件/访问日志 | 应用日志记录 `object_key`、`expires`、`caller`、`ticket_id`；若缺少应用埋点，回退到异常 `GetObject` 基线 | 本地签名不可在 CloudTrail 直接观测；仅靠 `GetObject` 难区分合法分享与泄露，需应用侧补签名审计 |
| Macie 任务/配置变更 | CloudTrail 管理事件（`CreateClassificationJob`、`UpdateClassificationJob`、`DisableMacie` 等，写卡时核对） | 发现能力被关闭、扫描范围缩小、频率降低且无审批时告警 | 自动化运维/成本优化；需变更单与主体基线 |
| GCP DLP 检查与模板变更 | Cloud Audit Logs 管理活动（`google.cloud.dlp.v2.*` 方法名写卡时核对） | 检查模板被删/放宽、infoType 被禁用、大规模 inspect 任务异常启动 | 合法模板迭代；Cloud Audit Logs 数据访问日志默认可能未开启（取决于配置） |

## 权限与前提

- AWS：只读 IAM 权限；CloudTrail 数据事件查询通常需要在 Athena 中对 CloudTrail Lake/日志桶表做 `SELECT`（表结构以现场 CloudTrail 表 schema 为准）。S3 访问日志可能投递到独立桶，先确认日志桶与本账号区域。
- GCP：具备 `dlp.infoTypes.list` 等只读权限，以及 Cloud Audit Logs 只读；不调用 `projects.content.inspect` 去扫描真实业务数据，除非在授权测试项目与合成数据上。
- 占位符：`<REGION>`、`<BUCKET>`、`<ACCOUNT_ID>`、`<PROJECT_ID>`、`<PREFIX>`、`<FINDING_ID>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`、`<EVENT_ID>`、`<USER>`。
- 导出 finding 与 `quote`/样本片段时放受控目录 `<EXPORT_DIR>`，对外报告只保留类型/计数/哈希。

## 完整命令

1. AWS 只读查询（参数与可用操作按当前 AWS CLI/API 文档核对）：

```bash
# Macie 会话与 finding 列表（finding_criteria JSON 结构按 Macie 2 API 文档核对）
aws macie2 get-macie-session --region <REGION>
aws macie2 list-findings --region <REGION> --max-results 25 > <EXPORT_DIR>/finding_ids.json
aws macie2 get-findings --region <REGION> --finding-ids <FINDING_ID> > <EXPORT_DIR>/finding_detail.json

# 桶公开访问与策略状态（只读）
aws s3api get-bucket-policy-status --bucket <BUCKET> --region <REGION>
aws s3api get-public-access-block --bucket <BUCKET> --region <REGION>
aws s3api get-bucket-policy --bucket <BUCKET> --region <REGION> > <EXPORT_DIR>/bucket_policy.json

# CloudTrail 管理事件历史查询（注意：事件历史不包含 S3 对象级数据事件）
aws cloudtrail lookup-events --region <REGION> \
  --lookup-attributes AttributeKey=EventName,AttributeValue=PutBucketPolicy \
  --start-time <START_TIME> --end-time <END_TIME> --max-results 50
```

2. CloudTrail 日志经 Athena 查询（需已在目标区域配置 CloudTrail 日志投递与 Athena 表；仅以合成表名/字段示意，现场按 Glue/Athena schema 核对）：

```sql
-- 统计高下载主体的 GetObject 次数与发送字节（时间、分区与字段名按现场表结构替换）
SELECT useridentity.arn AS actor,
       sourceipaddress AS src_ip,
       requestparameters.bucketname AS bucket,
       COUNT(*) AS get_count,
       SUM(CAST(bytesent AS BIGINT)) AS bytes_sent
FROM cloudtrail_logs
WHERE eventsource = 's3.amazonaws.com'
  AND eventname = 'GetObject'
  AND region = '<REGION>'
  AND from_iso8601_timestamp(eventtime) BETWEEN from_iso8601_timestamp('<START_TIME>') AND from_iso8601_timestamp('<END_TIME>')
GROUP BY 1, 2, 3
ORDER BY get_count DESC
LIMIT 50;
```

3. GCP DLP infoType 列表（只读；命令语法与过滤表达式以当前 `gcloud dlp info-types list --help` 核对）：

```bash
# 列出 infoType 名称与显示名，先确认项目/地域与权限，再抽样核对名称
gcloud dlp info-types list --project <PROJECT_ID> --filter="name:CREDIT_CARD" --limit=20
# 查看 infoType 描述（用于核对检测器版本差异）
gcloud dlp info-types describe CREDIT_CARD_NUMBER --project <PROJECT_ID>
```

4. 离线异常下载基线统计（把 S3 访问日志或 CloudTrail 数据事件导出为 CSV/JSONL 后运行，只输出聚合与脱敏占位）：

```bash
# 示例：从导出的 JSONL 事件中按主体统计 GetObject 次数、总字节与独立对象数
python3 - "<CLOUDTRAIL_JSONL>" <<'PY'
import json, sys
from collections import defaultdict
agg = defaultdict(lambda: {"count": 0, "bytes": 0, "objects": set()})
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        continue
    if str(ev.get("eventName", "")).lower() != "getobject":
        continue
    actor = str(ev.get("userIdentity", {}).get("arn") or "<UNKNOWN>")
    req = ev.get("requestParameters") or {}
    obj = f"{req.get('bucketName', '')}/{req.get('key', '')}"
    a = agg[actor]
    a["count"] += 1
    a["objects"].add(obj)
    try:
        a["bytes"] += int(ev.get("bytesSent") or ev.get("additionalEventData", {}).get("bytesTransferredOut", 0) or 0)
    except (ValueError, TypeError):
        pass
top = sorted(
    ({"actor": k, "get_count": v["count"], "bytes": v["bytes"], "objects": len(v["objects"])}
     for k, v in agg.items()),
    key=lambda x: (x["get_count"], x["bytes"]), reverse=True)[:20]
print(json.dumps({"actors": len(agg), "top": top}, ensure_ascii=False, indent=2))
PY
```

## 预期输出或字段样例

CloudTrail S3 数据事件合成样例（已省略敏感字段，字段以实际事件为准）：

```json
{
  "eventTime": "2026-12-24T04:20:00Z",
  "eventSource": "s3.amazonaws.com",
  "eventName": "GetObject",
  "awsRegion": "<REGION>",
  "userIdentity": {"type": "AssumedRole", "arn": "arn:aws:sts::<ACCOUNT_ID>:assumed-role/<ROLE>/<SESSION>"},
  "requestParameters": {"bucketName": "<BUCKET>", "key": "<OBJECT_KEY>"},
  "sourceIPAddress": "203.0.113.10",
  "userAgent": "<USER_AGENT>",
  "errorCode": null
}
```

桶策略状态样例：

```json
{"IsPublic": false}
```

GCP DLP finding 元数据样例（不保存 `quote` 原文）：

```json
{
  "infoType": {"name": "<INFOTYPE_NAME>"},
  "likelihood": "LIKELY",
  "location": {"byteRange": {"start": 0, "end": 32}},
  "resourceName": "//storage.googleapis.com/projects/_/buckets/<BUCKET>"
}
```

异常下载聚合输出样例：

```json
{
  "actors": 12,
  "top": [
    {"actor": "arn:aws:sts::<ACCOUNT_ID>:assumed-role/<ROLE>/<SESSION>", "get_count": 1800, "bytes": 524288000, "objects": 1400}
  ]
}
```

## 失败或空结果判据

- CloudTrail 查不到 `GetObject`：
  1. 先确认该桶是否开启了 S3 数据事件；**未开启时事件历史中不会有对象级读取**，`lookup-events` 也查不到数据事件，需改查 Lake/Athena 或 S3 访问日志，或在授权后评估补开数据事件。
  2. 若走 `lookup-events`，它面向管理事件历史（且有保留期限制），数据事件需查 CloudTrail Lake/Athena；核对时间窗与区域。
- 规则引用了 `CreatePresignedObject`/`CreatePresignedUrl` 之类的 CloudTrail 事件名而永久无命中：该事件不存在（预签名在客户端本地生成）；应改为应用侧签名审计埋点 + 下游 `GetObject`/`PutObject` 数据事件与 S3 访问日志关联。
- Macie 无 finding：确认 Macie 已启用、分类任务覆盖该桶/前缀、数据标识符启用齐全、对象格式可解析；空结果只代表未发现，不代表桶内无敏感数据。
- 桶策略检查显示公开但无敏感 finding：先确认桶用途（静态网站、公开数据集、CloudFront 源站 OAI/OAC 配置）与对象级标签，避免把「公开」直接等同「敏感泄露」；策略中 `Principal` 条件（`aws:SourceArn`/`aws:SourceAccount`）需展开核对。
- S3 访问日志为空或延迟：检查日志投递配置（目标桶、前缀、权限）与日志投递延迟；不要用空日志证明无访问。
- GCP infoType 列表为空或报权限错：核对项目 ID、调用地域/端点、IAM 权限与 API 是否启用；infoType 名称/可用性可能随版本变化，规则中不要硬编码未核对的名称。

## 对应事件与日志字段

| 来源与占位 | 事件/字段 | 用途 | 注意点 |
| --- | --- | --- | --- |
| CloudTrail 管理事件 `<LOG_PATH>` | `PutBucketPolicy`、`DeleteBucketPolicy`、`PutBucketAcl`、`PutPublicAccessBlock`、`DeletePublicAccessBlock`、Macie 任务/会话变更（写卡时核对） | 检测暴露面放宽与发现能力弱化 | 管理事件默认记录，但需确认组织跟踪覆盖所有区域 |
| CloudTrail S3 数据事件 `<LOG_PATH>` | `GetObject`、`PutObject`、`DeleteObject` 等（需显式开启数据事件） | 对象级下载/上传/删除审计、异常下载基线 | 事件量/成本高，按敏感桶与关键前缀选择性开启；`bytesSent`/`additionalEventData` 字段按事件实际结构核对 |
| S3 服务器访问日志 `<LOG_PATH>` | `time`、`remote_ip`、`requester`、`bucket`、`key`、`operation`、`status`、`bytes_sent`、`request_uri`、`user_agent` | 补足/交叉核验对象访问 | 日志延迟；可能含 URL 查询参数，共享前脱敏 |
| Macie Finding / EventBridge | `detail-type: "Macie Finding"`、`detail.type`、`detail.severity`、`detail.resourcesAffected` | 敏感发现与响应入口 | 采样/样本字段可能含敏感原文，注意访问控制 |
| GCP Cloud Audit Logs `<LOG_PATH>` | DLP 管理/数据访问活动（`google.cloud.dlp.v2.*` 方法名写卡时核对） | DLP 模板/任务变更与异常检查 | 数据访问日志是否开启取决于配置；不记录 `quote` 原文 |
| GCP DLP 检查结果 | `infoType.name`、`likelihood`、`location`、`resourceName`、`quote`（敏感） | 敏感发现分类与定位 | `quote` 属敏感片段，只在受控环境查看，不写入告警正文 |

规则方向（文档核对级，未实测）：

1. **敏感桶异常下载**：Macie finding 关联的桶/前缀在后续 24 小时内，同一 `userIdentity`/`sourceIPAddress` 的 `GetObject` 次数或 `bytesSent` 超过该主体 30 天基线 P99 的 5 倍，或出现新 User-Agent/非业务源 IP；CDN、备份、跨账号同步需白名单。
2. **桶策略公开/跨账号放宽**：`PutBucketPolicy`/`PutBucketAcl`/`DeletePublicAccessBlock` 使 `Principal` 含 `*` 或新增外部账号，且桶有敏感标签/finding；静态站点与日志投递桶按用途排除。
3. **预签名 URL 长有效期/批量签发**：应用签名审计日志中 `expires` 超过制度上限或同一主体短时间批量签发大量对象（需先补应用埋点；CloudTrail 无对应事件名）。
4. **发现能力弱化**：Macie 被禁用、分类任务范围排除敏感桶、DLP 模板/infoType 被删除且无变更单。

## 来源与许可

- Amazon Macie 官方文档与 API：<https://docs.aws.amazon.com/macie/latest/userguide/>、<https://docs.aws.amazon.com/macie/latest/APIReference/>（AWS 文档许可；2026-12 检索口径，finding 字段/操作名写卡时核对）。
- AWS CloudTrail 与 S3 官方文档：CloudTrail S3 数据事件、CloudTrail 事件历史与 Lake/Athena 查询、S3 服务器访问日志、桶策略/公共访问阻断、预签名 URL（<https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html>、<https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingServerSideLogging.html>、<https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html>，AWS 文档许可）。本卡明确：AWS API/CloudTrail 无 `CreatePresignedObject` 事件，预签名由客户端本地生成，见 S3 预签名文档。
- Google Cloud Sensitive Data Protection（DLP）官方文档：infoTypes 列表、检查/去标识与结果字段（<https://cloud.google.com/sensitive-data-protection/docs/infotypes-reference>、<https://cloud.google.com/sensitive-data-protection/docs/concepts>，Google Cloud 文档许可；2026-12 检索口径，infoType 名称与 gcloud 参数写卡时核对）。
- 取得时间与版本：2026-12-24；按官方文档静态核对，未连接 AWS/GCP 账号，未执行查询或扫描；阈值与规则为草稿。
- 许可：本卡自写正文、映射、命令与脚本片段采用 MIT；第三方文档与云服务文档沿用各自许可。适用条件：授权云环境只读审计与检测工程核对，不构成合规或数据泄露认定结论。
- 证据状态：文档核对
