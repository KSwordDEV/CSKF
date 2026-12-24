# DSPM 发现机制与检测映射

适用系统与版本：Amazon Macie（Macie 2 API，2026-12 检索的官方文档口径）与 Microsoft Purview（数据映射/敏感信息类型/敏感度标签，2026-12 检索的官方文档口径）；面向 S3 与 Purview 已接入数据源的敏感数据发现与暴露面核对 ｜ 权限与前提：只读权限（Macie `macie2:ListFindings`/`GetFindings`/`GetBucketStatistics`、S3 `GetBucketAcl`/`GetBucketPolicy`/`GetBucketPolicyStatus`/`GetPublicAccessBlock`；Purview 只读导出或报表权限）；不修改桶策略、不触发扫描任务、不下载对象内容 ｜ 完整命令：见 `## 完整命令`（AWS CLI 只读查询、导出 findings JSON 的 PowerShell/jq 汇总、Purview 导出事件字段核对） ｜ 预期输出或字段样例：finding 类型/严重度分布、公开访问桶计数、无分类策略桶/数据源清单、敏感发现与暴露路径关联结果 ｜ 失败或空结果判据：未开启 Macie 或未运行分类任务时 `findings=0` 只代表「未检测」，不代表「无敏感数据」；S3 对象级数据事件未开启时无下载审计；Purview 扫描范围不含某数据源时该源为覆盖盲区 ｜ 对应事件与日志字段：Macie Finding 事件（EventBridge `detail-type` 为 `Macie Finding`，字段以官方事件模式核对）；CloudTrail 管理事件（`CreateClassificationJob`/`UpdateClassificationJob`/`DisableMacie` 等，写卡时核对）；S3 服务器访问日志与 CloudTrail 数据事件；Purview 审核日志活动名（`DLPRuleMatch` 等，写卡时核对） ｜ 来源与许可：Amazon Macie、Amazon S3、AWS CloudTrail 与 Microsoft Purview 官方文档（2026-12 文档版）；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-118`，承接 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md) 的标签台账，并与 [数据血缘与 ROPA 检查卡](数据血缘与ROPA检查卡.md) 联动：DSPM 回答「敏感数据在哪里、谁暴露了它」，ROPA/血缘回答「为什么处理、流向哪里」。本卡为文档核对级映射，未连接真实云租户或执行扫描。

## 适用系统与版本

- **Amazon Macie（Macie 2）**：针对 S3 的托管数据安全服务。机制要点（按官方文档口径，细节写卡时核对）：
  - **自动发现**：对账户中 S3 存储桶进行清点，识别可公开访问、加密状态等；对符合条件的桶，Macie 可运行自动发现抽样分析（可配置），生成敏感数据发现结果。
  - **分类任务（classification job）**：一次性或周期性任务，指定 S3 桶/前缀范围与数据标识符，支持**托管数据标识符**（managed data identifiers，覆盖个人信息、金融、凭据等类别）与**自定义数据标识符**（正则 + 关键词 + 排除词/允许列表等）。
  - **结果（finding）**：按对象/桶产生，含发现类型（如敏感数据类别、策略/暴露类 finding）、严重度（描述与分数，字段路径写卡时核对）、受影响对象统计、样本片段/匹配上下文（可配置采样，注意其本身可能含敏感内容）。
- **Microsoft Purview**：
  - **数据映射（Data Map）**：扫描已注册的数据源（Azure 存储、SQL、本地文件系统等，支持范围随版本变化），自动或规则匹配分类，结合**敏感信息类型（SIT）**与**敏感度标签**。
  - **分类与标签**：内置/自定义分类规则、敏感信息类型与置信度阈值；自动标签策略按分类结果打标签；标签可驱动 DLP、访问控制与审计。
  - **数据安全态势管理（DSPM）视图**：聚合敏感数据资产、权限暴露、活动风险等；具体报表名称、API 与导出格式以 Purview 门户/文档当前版本为准（写卡时核对）。
- 两者共同关注：**发现覆盖范围**、**敏感判定依据**、**权限暴露面（公开/跨租户/过度授权）**、**发现结果严重度与业务标签的映射**，以及**误报/漏报基线**。

## 发现与检测映射

| 阶段 | 机制/数据源 | 可观测字段或事件（占位与核对提示） | 映射到统一字段 | 误报/盲区 |
| --- | --- | --- | --- | --- |
| 资产清点 | Macie 桶统计/清单 | 桶名、账户、区域、公开访问标记、加密状态（API 字段写卡时核对） | `object`、`source` | 清点不等于敏感内容扫描；空桶/日志桶也会出现 |
| 内容发现 | Macie 分类任务 / Purview 扫描 | finding `type`、严重度、受影响对象数、数据类别、采样字段（字段路径写卡时核对）；Purview 分类/标签结果、扫描状态 | `time`、`action=discover`、`result`、`severity`、`data_class` | 测试数据、合成数据、模板样例会触发；压缩/归档/加密对象可能无法扫描；采样导致漏报 |
| 权限暴露 | S3 `GetBucketPolicyStatus`/`GetBucketAcl`/`GetPublicAccessBlock`；Purview 权限/资产清单 | `IsPublic`、`Principal`、`Action`、`Resource`、`BlockPublicAcls` 等 | `object`、`action=policy_review`、`outcome`、`exposure=public/shared` | 公开桶未必含敏感数据；CloudFront/OAI、VPC endpoint 策略可能使判定与直觉不同 |
| 任务/配置变更 | CloudTrail 管理事件；Purview 审核日志/配置变更 | `eventName`（如 `CreateClassificationJob`、`UpdateClassificationJob`、`DisableMacie`，写卡时核对）、`userIdentity`、`requestParameters`、`eventTime` | `time`、`actor`、`action`、`object`、`result`、`source` | 合法的自动化运维变更；需结合变更单与时间窗 |
| 访问/下载 | S3 服务器访问日志、CloudTrail S3 数据事件；Purview 审核日志 | `eventTime`、`userIdentity`、`requestParameters.bucketName/key`、`sourceIPAddress`、`userAgent`、`bytesSent`、`errorCode`；Purview 活动名 `FileDownloaded`/`DLPRuleMatch` 等（写卡时核对） | `time`、`actor`、`object`、`action=read/download`、`outcome`、`orig_bytes` | 需显式开启对象级数据事件/访问日志；日志延迟与重复投递；未开启时为盲区 |

统一字段建议沿用库内检测映射口径：`event_time`（UTC ISO-8601）、`actor`（主体/身份）、`object`（资产/对象/桶/表）、`action`（discover/policy_review/read/export/config_change）、`outcome`（success/failure/denied/unknown）、`source_system`（macie/purview/s3_access_log/cloudtrail/unified_audit_log）、`severity`、`data_class`、`sensitivity_label`、`raw_ref`（平台 finding ID 或日志事件 ID 的哈希/编号，避免直接落敏感样本）。

## 权限与前提

- AWS 只读核对：IAM 具备 `macie2:GetMacieSession`、`macie2:ListFindings`、`macie2:GetFindings`、`macie2:ListClassificationJobs`、`macie2:GetBucketStatistics`、`s3:GetBucketAcl`、`s3:GetBucketPolicy`、`s3:GetBucketPolicyStatus`、`s3:GetPublicAccessBlock`、`cloudtrail:LookupEvents` 等只读权限（实际 Action 名写卡时核对）。
- 记录导出的 findings 与配置清单可能含对象路径、账号 ID、标签与采样片段：应保存到受控目录 `<EXPORT_DIR>`，对外交付前脱敏（移除采样原文、替换账号/桶名为占位符）。
- 占位符：`<BUCKET>`、`<ACCOUNT_ID>`、`<REGION>`、`<FINDING_ID>`、`<EXPORT_DIR>`、`<FINDINGS_JSON>`、`<LOG_PATH>`、`<USER>`、`<EVENT_ID>`。示例只使用文档示例桶名/合成 ID。

## 完整命令

1. AWS 侧只读核对（命令参数以当前 AWS CLI 与 Macie 2 API 文档为准，写卡时核对）：

```bash
# 确认当前账户/区域 Macie 状态（是否启用、自动发现与抽样配置）
aws macie2 get-macie-session --region <REGION>
# 查看分类任务列表与最近状态，确认扫描是否真的在运行/覆盖目标桶
aws macie2 list-classification-jobs --region <REGION> --max-results 50
# 列出当前 finding（可按严重度/类型过滤，--finding-criteria 的 JSON 结构按 API 文档核对）
aws macie2 list-findings --region <REGION> --max-results 25 > <EXPORT_DIR>/finding_ids.json
# 导出若干 finding 详情到受控目录（含敏感采样时注意访问控制）
aws macie2 get-findings --region <REGION> --finding-ids <FINDING_ID_1> <FINDING_ID_2> > <EXPORT_DIR>/findings_detail.json

# 逐个桶核对公开访问状态与阻断策略（只读，不改策略）
for b in $(aws s3api list-buckets --query 'Buckets[].Name' --output text); do
  echo "== $b"
  aws s3api get-bucket-policy-status --bucket "$b" 2>/dev/null || echo "no bucket policy"
  aws s3api get-public-access-block --bucket "$b" 2>/dev/null || echo "no public access block"
done
```

2. 离线汇总导出的 findings（PowerShell，适用于把只读导出复制到管理机后做统计；不打印采样内容）：

```powershell
# 读取云平台导出的 findings 数组，汇总类型、严重度与受影响桶；不输出 sample/敏感片段
$findings = Get-Content -LiteralPath '<FINDINGS_JSON>' -Raw | ConvertFrom-Json
$findings.findings | Group-Object type, severity.description |
    Sort-Object Count -Descending |
    Select-Object Count, Name |
    Format-Table -AutoSize
# 统计受公开访问/共享路径影响的资产（字段路径以实际导出 schema 为准）
$findings.findings |
    Where-Object { $_.type -match 'Policy|Public|Exposure' } |
    Select-Object id, type, severity.description, resourcesAffected |
    Format-List
```

3. Purview 侧只读核对路径（以 Purview 门户导出或审核日志为准，PowerShell/API 导出字段写卡时核对）：

```powershell
# 若使用 Purview 统一审核日志（ExchangeOnlineManagement 模块已连接且具备审核日志只读权限）
# 注意：活动名与 RecordType 随 Purview 版本变化，先小时间窗抽样核对，不要把示例名称当固定枚举
Search-UnifiedAuditLog -StartDate (Get-Date).AddDays(-1) -EndDate (Get-Date) `
    -RecordType DLPInfo -ResultSize 50 |
    Select-Object CreationDate, UserIds, Operations, RecordType |
    Format-Table -AutoSize
```

## 预期输出或字段样例

Macie finding 合成字段样例（只示意结构，实际键名/枚举以官方 schema 为准）：

```json
{
  "id": "<FINDING_ID>",
  "type": "SensitiveData:S3Object/Personal",
  "severity": {"description": "High", "score": 9.0},
  "accountId": "<ACCOUNT_ID>",
  "region": "<REGION>",
  "resourcesAffected": {
    "s3Bucket": {"name": "<BUCKET>"},
    "s3Object": {"key": "<OBJECT_KEY>", "eTag": "<ETAG>"}
  },
  "createdAt": "2026-12-24T02:00:00Z"
}
```

公开访问核对样例输出：

```text
== <BUCKET>
{"IsPublic": false}
{"BlockPublicAcls": true, "IgnorePublicAcls": true, "BlockPublicPolicy": true, "RestrictPublicBuckets": true}
```

## 失败或空结果判据

- `get-macie-session` 返回未启用或权限拒绝：说明账户/区域未开启 Macie 或无只读权限，`findings=0` 不能当作无敏感数据；先在授权范围内开启/补权限或改用其他扫描结果，并在报告里写明缺口。
- 分类任务列表为空或长期 `PAUSED/FAILED`：检查任务覆盖的桶/前缀、策略范围（排除桶）、对象大小/格式限制与失败原因；未覆盖的桶属于扫描盲区。
- findings 为空但桶内确有业务数据：核对是否关闭了自动发现、是否只对 `S3` 对象采样、对象是否为压缩包/归档存储/加密格式导致无法解析，以及分类规则是否只启用了部分数据标识符。
- 公开访问检查出现 `IsPublic=true`：先核对是否为静态网站、公开日志/分发桶等设计用途，再结合对象内容标签判断是否涉及敏感数据；不要直接把「公开桶数量」当成数据泄露数量。
- Purview 审核日志查询为空：先确认统一审核日志开启、时间范围与 RecordType/活动名正确，以及导出账号有审核日志只读角色；示例中的 RecordType 仅作定位线索（写卡时核对），不能据此断言「没有 DLP 事件」。
- 误报基线：新上线扫描 2–4 周内，测试桶、样例数据、共享模板、公共数据集常产生大量低价值 finding；应先建立桶/标签白名单与严重度阈值，再进入告警队列。

## 对应事件与日志字段

| 来源 | 事件/日志标识 | 关键字段 | 说明 |
| --- | --- | --- | --- |
| Amazon Macie Finding / EventBridge | `detail-type: "Macie Finding"`（规则目标为 EventBridge 时） | `detail.id`、`detail.type`、`detail.severity`、`detail.accountId`、`detail.region`、`detail.resourcesAffected`、`detail.createdAt` | 用于发现结果实时推送与告警；字段路径以 EventBridge 事件模式文档核对 |
| AWS CloudTrail 管理事件 `<LOG_PATH>` | `CreateClassificationJob`、`UpdateClassificationJob`、`DisableMacie`、`PutBucketPolicy` 等（写卡时核对） | `eventTime`、`eventName`、`userIdentity`、`requestParameters`、`sourceIPAddress`、`errorCode` | 发现任务停用、策略被放宽、分类范围被缩小等绕过动作 |
| S3 服务访问日志 / CloudTrail 数据事件 `<LOG_PATH>` | `GetObject`、`ListObjects`、`GetBucketAcl` 等 | `time`、`remote_ip`、`requester`、`bucket`、`key`、`operation`、`status`、`bytes_sent`；CloudTrail 数据事件 `requestParameters`、`userIdentity` | 需开启对象级数据事件或 S3 访问日志；用于异常下载与暴露后访问核对 |
| Microsoft Purview 审核日志 | 记录类型/活动名（如 `DLPInfo`、`DLPRuleMatch` 等，写卡时核对） | `CreationDate`、`UserId`、`Operation`、`RecordType`、`AuditData`（含策略/规则/敏感信息类型与设备/路径等字段，字段名随版本核对） | 结合 DLP 与分类标签核对；导出脱敏后再用于分析 |

检测/规则方向（文档核对级，未实测）：

1. **分类/发现能力被弱化**：CloudTrail 出现 `DisableMacie`、删除/停止关键分类任务、修改任务范围排除核心桶，或 Purview 中分类规则/自动标签策略被禁用；关联变更单与操作者基线，维护窗口外告警。
2. **敏感资产暴露到公开路径**：新出现 `IsPublic=true` 且该桶存在敏感标签/finding，或桶策略新增 `Principal: "*"` 的 `s3:GetObject`；先区分静态站点/CDN 设计，再按数据标签分级响应。
3. **发现后异常下载**：同一 finding 关联的桶/前缀在 24 小时内出现来自非常用 IP/新 userAgent 的 `GetObject` 数量或 `bytes_sent` 超基线，或出现 `ListObjects` 后批量跟进下载；误报来自备份/同步服务账号，需用 `userIdentity`/任务白名单排除。

## 来源与许可

- Amazon Macie 官方文档：Amazon Macie User Guide 与 Macie 2 API Reference（<https://docs.aws.amazon.com/macie/latest/userguide/>、<https://docs.aws.amazon.com/macie/latest/APIReference/>，Amazon Web Services 文档许可；2026-12 检索口径）。
- Amazon S3 与 AWS CloudTrail 官方文档：S3 访问日志、桶策略状态/公共访问阻断、CloudTrail S3 数据事件与事件历史（<https://docs.aws.amazon.com/AmazonS3/latest/userguide/ServerLogs.html>、<https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html>，AWS 文档许可）。
- Microsoft Purview 官方文档：数据映射与扫描、敏感信息类型、敏感度标签与自动标签、DSPM 与审核日志（<https://learn.microsoft.com/purview/>，Microsoft 文档许可；2026-12 检索口径，具体菜单/字段/活动名写卡时核对）。
- 取得时间与版本：2026-12-24；按官方文档机制与字段结构静态核对，未连接 Amazon/Microsoft 租户，未执行扫描或查询。相关标准与分类口径见 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md) 与 [法规基线](../../安全开发/应用安全工程/安全治理与合规/法规基线/README.md)。
- 许可：本卡自写正文、映射表与命令采用 MIT；第三方文档与产品文档沿用各自许可。适用条件：授权云租户/数据治理环境中的只读自查，不构成合规测评或数据泄露认定结论。
- 证据状态：文档核对
