# HL7 / DICOM AuditEvent 检测映射（B-DEEP-110）

适用系统与版本：ATNA（RFC 3881 / IHE ATNA）、HL7 v2 与 FHIR AuditEvent、DICOM PS3.15 Annex A 审计消息（事件码与字段按现场版本字典核对） ｜ 权限与前提：只读分析脱敏后的审计流与配置快照；不查询真实病历、不导出 PHI、不修改审计开关或 syslog 目标；仅隔离授权环境可做规则命中验证 ｜ 完整命令：见 `## 完整命令`（`jq` 规范化 FHIR AuditEvent、ATNA XML 抽取、离线 Python 规则初筛与脱敏输出） ｜ 预期输出或字段样例：`recorded`/`action`/`outcome`/`agent`/`entity`/`purposeOfUse` 规范化行、同一 `<USER_ID>` 或 `<PATIENT_ID>` 短时高频读取/导出计数、非零 `outcome` 与审计通道中断线索 ｜ 失败或空结果判据：审计事件未覆盖 DICOM 查询/导出或仅记录成功操作时，检测存在覆盖缺口；`entity.name`/`query` 含 PHI 时须先脱敏再分析；DICOM 事件码写卡时核对，不凭单条码值定性 ｜ 对应事件与日志字段：ATNA `EventID`/`EventActionCode`/`EventOutcomeIndicator`/`ActiveParticipant`/`ParticipantObjectIdentification`；FHIR `type`/`action`/`outcome`/`agent`/`entity`；`<EVENT_ID>`、`<LOG_PATH>`、`<PATIENT_ID>`、`<USER_ID>` ｜ 来源与许可：RFC 3881、HL7 FHIR AuditEvent、DICOM PS3.15 Annex A、IHE ATNA；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-110`；合规自查与留存口径见 [医疗审计与合规检查卡](../检查卡/医疗审计与合规.md)。本卡只做字段与规则方向映射，所有样例为合成占位，不含真实 PHI。

## 适用系统与版本

- 消息形态：ATNA RFC 3881 `AuditMessage` XML 经 syslog/TLS 传输；DICOM PS3.15 Annex A 审计事件消息（事件码如 `Application Activity`、`User Authentication`、`Read/Update/Delete DICOM Dataset`、`Query`、`Export` 等，编码写卡时核对）；FHIR AuditEvent 资源可通过 REST API 或批量导出获得。
- 字段映射主轴：谁（`agent`/`ActiveParticipant`）、何时（`recorded`/`EventDateTime`）、对什么（`entity`/`ParticipantObjectIdentification`）、做了什么（`action`/`EventActionCode`+`EventID`）、结果（`outcome`/`EventOutcomeIndicator`）、为何（`purposeOfUse`/`RoleIDCode`）、从哪来（`agent.network`/`NetworkAccessPointID`）。
- 事件码口径：DICOM 编码体系 `(code, DCM, display-name)`，例如 `(110100, DCM, "Application Activity")`、`(110114, DCM, "User Authentication")`、`(110108, DCM, "Read DICOM Dataset")` 等为常见方向性示例，正式上线须按 DICOM PS3.15 Annex A 与现场字典核对。
- 占位符：`<LOG_PATH>`、`<AUDIT_JSONL>`、`<EVENT_ID>`、`<USER_ID>`、`<PATIENT_ID>`、`<ROLE_ID>`、`<ORG_ID>`、`<HOSTNAME>`、`<OUT>`、`<TICKET_ID>`。

## 权限与前提

- 只读边界：只分析脱敏审计记录与字段字典；不触发患者记录访问、不修改 PACS/HIS 审计配置、不清除 syslog 队列。
- 脱敏要求：`ParticipantObjectName`、`entity.name`、`entity.query` 可能含姓名、证件号、病历号与检索条件，规范化输出只保留 `<PATIENT_ID>` 哈希/令牌与 `entity.what.reference` 占位。
- 前提：ATNA/FHIR/DICOM 审计已启用并集中到 `<LOG_PATH>`；已获得事件码字典、岗位角色矩阵、维护窗口与 clinical break-glass 台账。

## 完整命令

```bash
# 1) FHIR AuditEvent JSONL 规范化为统一列（只输出引用，不输出姓名/查询原文）
jq -r 'select(.resourceType=="AuditEvent") |
  [.recorded, (.type.coding[0].code // ""), (.action // ""), (.outcome // ""),
   ((.agent[0].who.reference // "")), ((.agent[0].network.address // "")),
   ((.entity[0].what.reference // "")), (.purposeOfUse // "")] | @tsv' <AUDIT_JSONL> | head -n 60

# 2) ATNA RFC 3881 XML（每行一条脱敏后的 AuditMessage）抽取关键属性
rg -o 'EventDateTime="[^"]*"|EventActionCode="[^"]*"|EventOutcomeIndicator="[^"]*"|UserID="[^"]*"|ParticipantObjectID="[^"]*"' <LOG_PATH> | head -n 60
```

参数就地说明：`jq` 把 FHIR 字段压成制表符列，只取 `what.reference` 占位而不取 `entity.name`；`rg -o` 从 XML 文本只抽取指定属性，不输出可能含 PHI 的 `ParticipantObjectName`；实际 XML 转义与命名空间按现场管道核对。

```bash
# 3) 离线规则初筛：输入为脱敏规范化 JSONL（含 time, action, outcome, user_id, patient_id, purpose_of_use, entity_count）
python3 - <AUDIT_JSONL> <OUT> <<'PY'
import collections, json, sys
from datetime import datetime, timedelta, timezone

path, out_path = sys.argv[1:3]
events = []
with open(path, encoding='utf-8') as fh:
    for line in fh:
        if not line.strip():
            continue
        r = json.loads(line)
        try:
            dt = datetime.fromisoformat(str(r['time']).replace('Z','+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            events.append((dt.astimezone(timezone.utc), r))
        except (ValueError, KeyError):
            continue
events.sort(key=lambda x: x[0])
hits = collections.Counter()
# 单用户 10 分钟内读取/导出 >= 20 个不同患者对象（阈值按临床业务调优）
by_user = collections.defaultdict(list)
for t, r in events:
    if str(r.get('action')) in ('R', 'E') and r.get('patient_id'):
        by_user[r.get('user_id', '<USER_ID>')].append((t, r.get('patient_id')))
for user, items in by_user.items():
    for i, (t, pid) in enumerate(items):
        window = [p for t2, p in items[i:i+50] if (t2 - t) <= timedelta(minutes=10)]
        if len(set(window)) >= 20:
            hits['bulk_patient_access'] += 1
            break
# 认证/授权失败与非治疗目的访问初筛
for t, r in events:
    if str(r.get('outcome')) not in ('0', '4', None):
        hits['serious_failure_outcome'] += 1
    if r.get('purpose_of_use') and r.get('purpose_of_use') not in ('TREATMENT', 'PAYMENT', 'HEALTHCAREOPERATIONS', '<APPROVED_PURPOSE>'):
        hits['unusual_purpose_of_use'] += 1
    if int(r.get('entity_count') or 0) > 10 and str(r.get('action')) == 'E':
        hits['bulk_export_hint'] += 1
result = {'events_parsed': len(events), 'hits': dict(hits)}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
print(json.dumps(result, ensure_ascii=False))
PY
```

参数就地说明：`bulk_patient_access` 以「单用户 10 分钟 ≥20 个不同 `<PATIENT_ID>`」为初筛阈值，须按科室与业务量调优；`serious_failure_outcome` 统计 `outcome` 为 `8`/`12` 等严重失败的条目；`unusual_purpose_of_use` 的允许集合按组织批准用途核对；输出只含计数，不输出用户与患者真实标识。

## 预期输出或字段样例

规范化字段合成样例（仅占位符）：

```text
2026-12-24T02:15:03Z  110108  R  0  Practitioner/<USER_ID>  <HOSTNAME>  Patient/<PATIENT_ID>  TREATMENT
```

规则初筛合成输出：

```json
{"events_parsed": 98400, "hits": {"bulk_patient_access": 1, "serious_failure_outcome": 7, "bulk_export_hint": 2}}
```

## 失败或空结果判据

- 无审计事件：先核对 ATNA/FHIR/DICOM 审计开关、syslog/TLS 通道与接收端索引；空结果属覆盖缺口。
- 只有成功事件或缺少 `action`/`outcome`：无法判定失败与导出行为，须补齐字段映射后再上规则。
- `events_parsed` 远小于原始行数：`time` 格式或时区不统一会导致丢弃，须统一 ISO-8601 带偏移再重跑。
- DICOM 事件码含义不明：写卡时核对 DICOM PS3.15 Annex A 与现场字典；不在未核对时把某码值直接映射为「数据泄露」。
- 命中不等于违规：初筛计数需结合角色、科室、工单与 break-glass 审批复核，不能单凭阈值告警定性。

## 对应事件与日志字段

| 来源 | `<EVENT_ID>` / 事件方向 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| ATNA RFC 3881 | `EventID`（编码写卡时核对）、`EventActionCode`、`EventOutcomeIndicator` | `EventDateTime`、`ActiveParticipant/UserID`、`UserIsRequestor`、`RoleIDCode`、`NetworkAccessPointID`、`ParticipantObjectID`、`ParticipantObjectIDTypeCode` | 认证、读写、查询与导出审计；`ParticipantObjectName` 脱敏处理 |
| DICOM PS3.15 Annex A | 应用活动、用户认证、数据集读/建/改/删、查询、导入/导出（码值写卡时核对） | `(code, DCM, display-name)`、`EventActionCode`、`EventOutcomeIndicator`、`ParticipantObjectID` | PACS 影像访问与传输观测；码值与版本核对 |
| FHIR AuditEvent | `AuditEvent` 资源 `type`/`action`/`outcome` | `recorded`、`agent.who`/`agent.network`、`entity.what`/`entity.type`/`entity.detail`、`source.site`、`purposeOfUse` | API 与互操作审计；`entity.query` 可能含 PHI 须脱敏 |
| 合规与审批台账 | break-glass 与批量导出审批 | `<TICKET_ID>`、`<USER_ID>`、`<ROLE_ID>`、`approved_purpose`、`window_start`/`window_end` | 误报排除与例外登记；与 [医疗审计与合规检查卡](../检查卡/医疗审计与合规.md) 的留存台账衔接 |

## 规则方向与误报对照

- 规则方向：
  1. 批量 PHI 读取/导出：单用户短时访问大量不同 `<PATIENT_ID>`，或 `action=E` 且 `entity` 数量超阈值，且无 `<TICKET_ID>`/批准用途。
  2. 认证与授权失败聚集：同一 `<USER_ID>` 或来源短时多次 `outcome` 为 `8`/`12` 后出现成功访问。
  3. 非职责/非治疗目的访问：`purposeOfUse` 不在批准集合、角色与科室不匹配、非工作时段访问敏感患者对象。
  4. 审计通道异常：ATNA/FHIR 审计事件骤降、syslog 断流或 `EventOutcomeIndicator` 全为成功但业务侧存在查询日志（采集被旁路线索）。
- 误报与调优：急诊抢救 break-glass、会诊与转诊、公共卫生统计、灾备演练与历史数据迁移会造成集中批量读取；按科室、角色、批准用途与 `<TICKET_ID>` 降级而不删除原审计；研发/测试环境与生产审计流应分索引，避免测试合成患者拉高阈值；阈值按科室周基线分位数设定而非全局固定值。本卡未在真实医疗系统运行或复验命中，证据状态为 `文档核对`。

## 来源与许可

- 来源：IETF RFC 3881《Audit Record Storage and Transfer for Healthcare Information Systems》；HL7 FHIR `AuditEvent` 规范；DICOM PS3.15 Annex A（审计事件词典）；IHE ATNA 技术框架；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-110`。
- 版本与取得时间：按公开标准通用结构核对，未取得现场版本字典与真实审计流；取得时间 2026-12-24。
- 许可：上述标准归各自发布方所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权医疗信息系统的只读审计映射与规则初筛；不处理真实 PHI、不修改审计配置；具体事件码、字段与阈值以现场字典与业务基线核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。字段映射与规则脚本依据公开标准静态核对，未在真实 HIS/EMR/PACS 或 ATNA/FHIR 通道运行；`<EVENT_ID>`/DICOM 码值须写卡时核对。
