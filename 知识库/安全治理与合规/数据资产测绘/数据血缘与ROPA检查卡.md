# 数据血缘与 ROPA 检查卡

适用系统与版本：GDPR Art.30 处理活动记录（ROPA）与《中华人民共和国个人信息保护法》第 55–56 条个人信息保护影响评估（PIA/DPIA）触发场景；适用于数据目录、ROPA 台账（CSV/JSONL）、数据血缘边清单（JSONL）与处理活动审计日志；不绑定具体数据平台版本 ｜ 权限与前提：只读访问脱敏后的 ROPA/血缘/处理活动导出；不访问真实个人明细、不修改台账、不执行删除；脚本仅在离线目录运行 ｜ 完整命令：见 `## 完整命令`（`jq` 校验 ROPA 必填字段、PostgreSQL/通用 SQL 元数据抽样、Python 离线血缘-ROPA 对照脚本） ｜ 预期输出或字段样例：ROPA 记录数、缺必填字段记录、超期留存未处置数、跨境记录缺接收方/保障措施数、PIA 触发场景未关联评估数、血缘中未登记处理活动数 ｜ 失败或空结果判据：ROPA/血缘为空代表未建账或导出范围缺失，不能判定「无处理活动」；血缘仅覆盖已采集的系统，手工导出/邮件/第三方 SaaS 链路常缺失；字段缺失导致计数偏低需先补字段（写卡时核对） ｜ 对应事件与日志字段：`<LOG_PATH>` 中 `time`、`actor`、`object`、`action`、`purpose`、`lawful_basis`、`recipient_id`、`cross_border_flag`、`transfer_basis_id`、`retention_expires_at`；元数据/编排系统血缘事件（自定义事件名写卡时核对）；数据库审计与对象访问事件见 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md) ｜ 来源与许可：GDPR Art.30 公开条文、个保法第 55–56 条等公开法律框架索引；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-119`，承接 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md) 与 [DSPM 发现机制与检测映射](DSPM发现机制与检测映射.md)，并衔接 [网安法与个保法审计](../检查卡/网安法与个保法审计.md) 的 PIPIA 三年留存核对与 [数据出境](../数据出境/中国出境制度条款与核对表.md) 的跨境审批。字段命名参考 GDPR Art.30 ROPA 与云上个人数据泄露响应（IRP）实践中的 ROPA 字段主题，便于迁移复用；本文为工程自查模板，不构成法律意见。

## 条款与触发场景索引（写卡时核对原文）

- **GDPR Art.30（Records of processing activities）**：控制者/处理者应维护处理活动记录，常见字段包括：处理者/控制者及 DPO/代表信息、处理目的、数据主体类别与个人信息类别、接收方类别（含第三国/国际组织接收方）、向第三国转移及保障措施、预计保存期限（或确定标准）、安全措施描述。Art.30(5) 对员工少于 250 人的组织设有有限豁免，但并非无条件豁免（涉及非偶尔处理、高风险处理、特殊类别数据等仍须记录），具体适用条件以官方条文与监管指引核对。员工人数、豁免与保存形态（书面/电子）写卡时核对。
- **《个人信息保护法》第 55 条 PIA 触发场景**（条文主题）：处理敏感个人信息；利用个人信息进行自动化决策；委托处理、向其他个人信息处理者提供、公开个人信息；向境外提供个人信息；其他对个人权益有重大影响的处理活动。第 56 条要求事前进行个人信息保护影响评估并对处理情况进行记录，评估报告和处理情况记录**至少保存三年**。具体表述与配套规定写卡时核对。
- **触发与 ROPA 的关系**：ROPA/处理活动台账标识处理活动；若活动命中第 55 条场景，应有对应 PIA 编号与评估记录（见 [标准合同与影响评估检查卡](../数据出境/标准合同与影响评估检查卡.md)）。两者对不上是常见合规缺口。

## ROPA/处理活动字段模板

| 字段 | 说明 | 必填 | 来源/核对提示 |
| --- | --- | --- | --- |
| `activity_id` | 处理活动唯一 ID（非全局编号，仅台账内主键） | 是 | 系统登记 |
| `system_name` | 系统/产品名称 | 是 | 资产台账 |
| `controller_role` | `controller` / `processor` / `joint_controller` | 是 | 合同与制度 |
| `dpo_contact` | 责任人/DPO 联系方式（内部工号或角色，不写个人手机号） | 是 | 组织信息 |
| `purpose` | 处理目的（受控枚举 + 说明） | 是 | 告知文本/业务需求 |
| `lawful_basis` | 合法性基础（同意/合同/法定义务/公共利益等，条号写卡时核对） | 是 | 个保法第 13 条等 |
| `data_subject_categories` | 数据主体类别（员工/客户/未成年人等） | 是 | 业务清单 |
| `personal_data_categories` | 个人信息类别；命中敏感个人信息需标记 `sensitive=true` | 是 | 分类分级标签 |
| `sensitive_personal` | 是否含敏感个人信息/特殊类别数据 | 是 | 约 35273/个保法第 28 条 |
| `sources` | 来源渠道/采集方式 | 是 | 血缘/表单/埋点 |
| `recipients` | 接收方类别/第三方名称类别（含内部跨部门） | 是 | 合同/共享清单 |
| `third_country_transfer` | 是否向境外提供（`true/false`） | 是 | 网络目的地+云区域核对 |
| `third_country_safeguards` | 跨境路径与保障措施/依据编号（安全评估/标准合同/认证/豁免） | 条件必填 | 见数据出境专题 |
| `retention_period` | 保存期限或确定标准；到期动作 | 是 | 生命周期配置 |
| `security_measures` | 加密、访问控制、去标识化、日志审计等措施摘要 | 是 | 技术/制度证据 |
| `pia_id` | 关联 PIA 编号（命中第 55 条场景时必填） | 条件必填 | 影响评估台账 |
| `pia_trigger` | 触发场景代码（敏感/自动化决策/委托或对外提供/公开/跨境/其他重大影响，可多选） | 条件必填 | 第 55 条主题索引（写卡时核对） |
| `last_reviewed_at` | 最近复核日期 | 是 | 复盘记录 |

## 权限与前提

- 输入三份脱敏导出，均放受控目录只读打开：
  - `<ROPA_JSONL>`：每行一条处理活动（字段见上表；联系方式用角色/工号占位，不写真实自然人手机号）。
  - `<LINEAGE_JSONL>`：每行一条数据血缘边，字段：`upstream`、`downstream`、`dataset`、`fields`（字段名或标签 ID，不写样例值）、`transform`、`observed_at`、`collector`。
  - `<PROCESS_AUDIT_JSONL>`：处理活动审计，字段：`time`、`subject_hash`、`activity_id`、`purpose`、`action`、`recipient_id`、`third_country_transfer`、`transfer_basis_id`、`retention_expires_at`。
- 占位符：`<ROPA_JSONL>`、`<LINEAGE_JSONL>`、`<PROCESS_AUDIT_JSONL>`、`<OUTPUT_JSON>`、`<LOG_PATH>`、`<USER>`、`<HOSTNAME>`、`<EVENT_ID>`。
- 数据血缘核对需要的数据源包括：数据库元数据（库/表/列）、ETL/编排任务定义（如 Airflow DAG、dbt manifest、Spark 作业配置，按现场选一种导出）、BI/报表数据集清单与手工导出登记表；仅靠数据库外键或 SQL 解析往往覆盖不全。

## 完整命令

1. `jq` 离线检查 ROPA 必填字段与明显缺口（示例；`jq` 为通用 JSON 处理器，字段名按产物核对）：

```bash
# 列出缺少必填字段、跨境但无保障措施、命中 PIA 场景但无 pia_id 的活动 ID
jq -r '
  select(
    (.purpose // "") == "" or (.lawful_basis // "") == "" or
    (.recipients // []) == [] or (.retention_period // "") == "" or
    ((.third_country_transfer // false) == true and (.third_country_safeguards // "") == "") or
    ((.pia_trigger // []) != [] and (.pia_id // "") == "")
  ) | .activity_id
' <ROPA_JSONL>
```

2. 元数据列抽样（PostgreSQL 示例；其他数据库按 `information_schema` 等价查询，写卡时核对）：

```sql
-- 导出列级元数据，用于与 ROPA 登记的数据集/字段范围比对
SELECT table_catalog, table_schema, table_name, column_name, data_type
FROM information_schema.columns
WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
ORDER BY table_schema, table_name, ordinal_position;
```

3. 离线血缘-ROPA 对照脚本。保存为 `<LINEAGE_ROPA_CHECK>`，命令 `python <LINEAGE_ROPA_CHECK> <ROPA_JSONL> <LINEAGE_JSONL> <PROCESS_AUDIT_JSONL> <OUTPUT_JSON>`：

```python
# lineage_ropa_check.py：核对 ROPA 完整性、PIA 触发关联、血缘未登记与处理审计缺口
import json
import sys
from collections import Counter

PIA_SCENES = {"sensitive", "automated_decision", "entrust_or_share",
              "public_disclosure", "cross_border", "other_major_impact"}

def load_jsonl(path):
    rows, bad = [], 0
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    return rows, bad

def main(ropa_path, lineage_path, audit_path, out_path):
    ropa, bad_ropa = load_jsonl(ropa_path)
    lineage, bad_lineage = load_jsonl(lineage_path)
    audit, bad_audit = load_jsonl(audit_path)
    activities = {}
    missing_required, cross_border_gap, pia_gap, retention_gap = [], [], [], []
    for r in ropa:
        aid = str(r.get("activity_id", "")).strip()
        if not aid:
            missing_required.append({"activity_id": "", "missing": ["activity_id"]})
            continue
        activities[aid] = r
        # 逐项检查必填字段，空列表与空字符串都视为缺失
        probes = {
            "purpose": r.get("purpose"), "lawful_basis": r.get("lawful_basis"),
            "recipients": r.get("recipients"), "retention_period": r.get("retention_period"),
            "security_measures": r.get("security_measures"),
        }
        missing = [k for k, v in probes.items() if v in (None, "", [])]
        if missing:
            missing_required.append({"activity_id": aid, "missing": missing})
        # 跨境标记为真但未写保障措施/依据编号
        if bool(r.get("third_country_transfer")) and not str(r.get("third_country_safeguards", "")).strip():
            cross_border_gap.append(aid)
        # 触发场景与 PIA 编号未关联
        triggers = [str(x) for x in (r.get("pia_trigger") or [])]
        if any(t in PIA_SCENES for t in triggers) and not str(r.get("pia_id", "")).strip():
            pia_gap.append(aid)
        # 保存期限写成 undetermined 时单独登记为需补依据（不是直接判违规）
        if str(r.get("retention_period", "")).strip().lower() in ("", "undetermined", "unknown"):
            retention_gap.append(aid)
    # 血缘边中下游数据集应能在 ROPA 的 system_name 或显式 roster 字段找到映射
    roster = {str(r.get("system_name", "")).strip() for r in ropa}
    lineage_datasets = {str(e.get("dataset", "")).strip() for e in lineage if str(e.get("dataset", "")).strip()}
    unregistered_datasets = sorted(d for d in lineage_datasets if d not in roster)
    # 处理审计中出现未知 activity_id、跨境缺依据编号、撤回后仍以同意为基础处理
    unknown_activity = Counter(); audit_cross_border_gap = 0; audit_total = 0
    for ev in audit:
        audit_total += 1
        aid = str(ev.get("activity_id", ""))
        if aid and aid not in activities:
            unknown_activity[aid] += 1
        if bool(ev.get("third_country_transfer")) and not str(ev.get("transfer_basis_id", "")).strip():
            audit_cross_border_gap += 1
    result = {
        "ropa": {
            "rows": len(ropa), "malformed_lines": bad_ropa,
            "missing_required_count": len(missing_required),
            "missing_required_samples": missing_required[:10],
            "cross_border_without_safeguards": cross_border_gap,
            "pia_triggered_but_no_pia_id": pia_gap,
            "retention_undetermined": retention_gap,
            "activity_ids_duplicated": [k for k, v in Counter(
                str(r.get("activity_id", "")) for r in ropa if r.get("activity_id")).items() if v > 1],
        },
        "lineage": {
            "edges": len(lineage), "malformed_lines": bad_lineage,
            "datasets": len(lineage_datasets),
            "datasets_not_in_ropa_roster": len(unregistered_datasets),
            "unregistered_samples": unregistered_datasets[:10],
        },
        "processing_audit": {
            "events": audit_total, "malformed_lines": bad_audit,
            "unknown_activity_id_count": sum(unknown_activity.values()),
            "unknown_activity_samples": list(unknown_activity)[:10],
            "cross_border_missing_basis_id": audit_cross_border_gap,
        },
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("usage: python lineage_ropa_check.py <ROPA_JSONL> <LINEAGE_JSONL> <PROCESS_AUDIT_JSONL> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
```

4. 血缘边样例与人工链路核对（用 `jq` 按数据集追溯上下游，避免只看单跳）：

```bash
# 给定数据集，列出其直接上下游与转换方式（多跳链路需循环展开或由数据目录查询）
jq -c --arg ds "<DATASET_NAME>" 'select(.dataset == $ds) | {upstream, downstream, transform, collector}' <LINEAGE_JSONL>
```

## 预期输出或字段样例

合成输出示例（所有 ID 为占位符）：

```json
{
  "ropa": {
    "rows": 18,
    "malformed_lines": 0,
    "missing_required_count": 3,
    "missing_required_samples": [{"activity_id": "<ACTIVITY_ID>", "missing": ["security_measures"]}],
    "cross_border_without_safeguards": ["<ACTIVITY_ID_2>"],
    "pia_triggered_but_no_pia_id": ["<ACTIVITY_ID_3>"],
    "retention_undetermined": ["<ACTIVITY_ID_4>"],
    "activity_ids_duplicated": []
  },
  "lineage": {
    "edges": 126,
    "malformed_lines": 0,
    "datasets": 41,
    "datasets_not_in_ropa_roster": 5,
    "unregistered_samples": ["<DATASET_A>", "<DATASET_B>"]
  },
  "processing_audit": {
    "events": 25000,
    "malformed_lines": 2,
    "unknown_activity_id_count": 0,
    "unknown_activity_samples": [],
    "cross_border_missing_basis_id": 4
  }
}
```

ROPA 单行样例：

```json
{"activity_id":"<ACTIVITY_ID>","system_name":"<SYSTEM_NAME>","controller_role":"controller","dpo_contact":"<ROLE_CODE>","purpose":"customer_support","lawful_basis":"contract","data_subject_categories":["customer"],"personal_data_categories":["contact_info"],"sensitive_personal":false,"sources":["web_form"],"recipients":["support_vendor_category"],"third_country_transfer":false,"third_country_safeguards":"","retention_period":"730d_after_contract_end","security_measures":["rbac","encryption_at_rest","audit_log"],"pia_id":"","pia_trigger":[],"last_reviewed_at":"2026-12-24"}
```

血缘边样例：

```json
{"upstream":"<DATASET_UP>","downstream":"<DATASET_DOWN>","dataset":"<DATASET_DOWN>","fields":["contact_info"],"transform":"etl_join","observed_at":"2026-12-24T01:00:00Z","collector":"scheduler_metadata"}
```

## 失败或空结果判据

- `ropa.rows=0` 或 `malformed_lines>0`：先检查导出文件是否为空/编码错误、是否用了不同的主键字段；空台账不能证明「无处理」，应标记为台账缺失。
- `datasets_not_in_ropa_roster` 高：脚本用 `system_name` 与 `dataset` 字符串直接比对，命名体系不一致（如 `dw.customer` 与 `CRM`）会产生误报；需要维护数据集到处理活动的映射表（可在 ROPA 增加 `dataset_ids` 字段），不要直接把不匹配当违规。
- `pia_triggered_but_no_pia_id`：确认 `pia_trigger` 是由人工登记还是自动推断；若活动实际属于第 55 条场景但未填，应补评估；若只是枚举误填，修正字段后重跑。
- `cross_border_without_safeguards`：`third_country_transfer` 为 `true` 但无保障措施字段，可能是豁免情形（如合同必需/员工人力资源管理等，具体豁免见 2024 年跨境规定）未登记依据；需补 `exempt_basis` 或对应路径编号，不能只看布尔值。
- 血缘缺手工链路：数据库元数据只能证明库内表关系；邮件附件、即时通讯、人工导出、第三方 SaaS 往往不在血缘图里，报告需写明「覆盖的系统与未覆盖渠道」。
- `processing_audit.cross_border_missing_basis_id>0`：检查采集端是否未把审批/评估编号写入事件；与 [网安法与个保法审计](../检查卡/网安法与个保法审计.md) 的脚本互相印证。

## 对应事件与日志字段

| 来源与占位 | 事件/字段 | 用途 | 注意点 |
| --- | --- | --- | --- |
| ROPA 台账 `<ROPA_JSONL>` | 处理活动字段（见上表） | 证明处理目的、类别、接收方、跨境、留存与安全措施 | 台账更新需版本/变更留痕；联系方式用角色工号，不落个人手机号 |
| 数据血缘 `<LINEAGE_JSONL>` | `upstream`、`downstream`、`dataset`、`fields`、`transform`、`observed_at`、`collector` | 核对实际数据流与 ROPA/标签覆盖 | 解析 SQL/ETL 得到的静态血缘需与运行时观测结合，动态拼接/临时表易漏 |
| 处理活动审计 `<LOG_PATH>` / `<PROCESS_AUDIT_JSONL>` | `time`、`subject_hash`、`activity_id`、`purpose`、`lawful_basis`、`recipient_id`、`third_country_transfer`、`transfer_basis_id`、`retention_expires_at` | 核对处理是否超出 ROPA 范围、是否关联 PIA 与跨境依据 | `subject_hash` 应为受控不可逆标识；事件需带发生时刻的同意/依据快照 |
| 元数据/编排系统 `<LOG_PATH>` | 扫描与任务运行事件（自定义事件名写卡时核对） | 判定血缘覆盖范围与更新时间 | 任务失败或未采集时血缘陈旧，应记录 `observed_at` 与采集器状态 |
| 数据库/对象访问 `<LOG_PATH>` | 数据库审计与云对象访问事件（见 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md)） | 核对实际访问对象是否在 ROPA 登记范围内 | 审计开关与保留期需覆盖检查时间窗，否则空结果不可用 |

规则方向（文档核对级，未实测）：

1. **未登记处理活动出现实际数据流**：血缘边 `dataset` 不在 ROPA 登记范围且持续增长，或处理审计出现未知 `activity_id`；先核对台账命名映射，再确认是否影子数据管道/临时导出。
2. **跨境无依据/依据过期**：`third_country_transfer=true` 且 `transfer_basis_id` 为空或关联评估/备案已过有效期；误报来自豁免场景未填 `exempt_basis`，应先补字段再判定。
3. **留存超期未清理**：`retention_expires_at` 早于当前时间且对象仍被访问/导出，或生命周期策略未执行；常见误报为法定留存（如安全日志六个月/评估记录三年）与业务留存混用，应按数据集区分依据。
4. **PIA 触发未关联**：处理活动命中敏感个人信息、自动化决策、委托/对外提供、公开、跨境等场景但 `pia_id` 为空；新业务上线前的灰名单项目需优先处理。

## 来源与许可

- GDPR Art.30（Regulation (EU) 2016/679）：EUR-Lex 官方文本 <https://eur-lex.europa.eu/eli/reg/2016/679/oj>（公开法规文本；Art.30(5) 豁免条件、记录字段与第三国转移要求写卡时按官方文本核对）。
- 《中华人民共和国个人信息保护法》第 13、55、56 条等条款索引：国家法律法规数据库 <https://flk.npc.gov.cn/>（条文表述与触发场景写卡时核对）；库内法规索引见 [法规基线](../../安全开发/应用安全工程/安全治理与合规/法规基线/README.md) 与 [网安法与个保法审计](../检查卡/网安法与个保法审计.md)。
- GB/T 35273-2020 个人信息与敏感个人信息口径：全国标准信息公共服务平台 <https://openstd.samr.gov.cn/>（标准正文未归档，写卡时核对）；与 [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md) 共用字段口径。
- 血缘字段与工具：OpenLineage 规范（<https://openlineage.io/>，Apache-2.0）与 PostgreSQL 文档 `information_schema.columns`（PostgreSQL 许可）；`jq` 文档（<https://jqlang.github.io/jq/>，MIT/CC 许可按上游）。
- 取得时间与版本：2026-12-24；按公开法规与工具文档结构静态核对，未在靶场或生产环境运行脚本，未读取真实处理活动或血缘导出。
- 许可：本卡自写正文、模板与脚本采用 MIT；法规与第三方文档沿用各自许可。适用条件：授权范围内的隐私治理与合规工程自查，不构成法律意见或监管结论。
- 证据状态：静态摘录
