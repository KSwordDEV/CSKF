# PBOM 与隐私设计检查卡

适用系统与版本：以 GDPR 第 25 条（Data protection by design and by default）为设计评审基线，使用 OWASP CycloneDX 数据组件（`type: "data"`）与属性表达隐私物料清单（PBOM，Privacy Bill of Materials）的系统/产品设计评审；CycloneDX 1.5/1.6 规范，CycloneDX CLI 按安装版本核对 ｜ 权限与前提：只读核对设计文档、数据流与 PBOM JSON、ROPA/DPIA 索引、默认配置与 SDK 清单；不访问生产个人数据、不修改产品默认设置、不代行 DPIA 审批 ｜ 完整命令：见 `## 完整命令`（`jq` 校验 PBOM 数据组件必填字段与默认隐私设置、离线 Python 设计评审打分/缺口清单、CycloneDX CLI 校验命令形态） ｜ 预期输出或字段样例：数据资产数、缺目的/合法性基础/保存期限/接收方/跨境标记/DPIA 关联的资产数、默认收集开关风险、敏感类别缺失加密/伪名化数；合成 JSON 与 CycloneDX 片段 ｜ 失败或空结果判据：PBOM 为空或 `components` 无 `type=data` 说明未建立数据清单，不等于无个人数据；`properties` 缺失可能是团队未约定命名（非规范强制字段），需按本卡字段清单补；默认开关字段缺失不能判「默认关闭」，需查产品配置与客户端 SDK；DPIA 编号为空可能是未触发或未登记，需对照第 35 条触发条件人工判断 ｜ 对应事件与日志字段：`<PBOM_JSON>` 中 `metadata`/`components[].type=data`/`name`/`version`/`properties`、`dependencies`；`<PRIVACY_REVIEW_JSONL>` 中 `review_id`、`system_id`、`pbom_version`、`data_asset_id`、`purpose`、`lawful_basis`、`retention`、`recipient`、`cross_border`、`default_collection`、`dpia_ref`、`reviewer`、`result`；设计评审/配置变更记录 `<LOG_PATH>`，数据访问/同意/保留清理日志字段写卡时核对 ｜ 来源与许可：GDPR Art.25/5/30/35 官方文本（EUR-Lex）、OWASP CycloneDX 规范与文档（Apache-2.0）、OWASP PBOM 项目文档；自写脚本与检查表 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-132`，衔接 [标准合同与影响评估检查卡](../数据出境/标准合同与影响评估检查卡.md)（`B-DEEP-127`）与库内 [网安法与个保法审计](../检查卡/网安法与个保法审计.md)（`B-AUDIT-35`）：把隐私设计与默认隐私落到可评审字段和 PBOM 数据组件清单。GDPR 与 CycloneDX 原文未随库归档，条款与规范字段以官方现行文本核对（写卡时核对）。

## 适用系统与版本

- **GDPR 第 25 条隐私设计与默认隐私（按官方文本核对）**：
  - **Art. 25(1) 按设计保护**：控制者应在确定处理方式时及处理本身中，实施适当的技术和组织措施（如伪名化），以有效落实数据保护原则（数据最小化等）并将保障措施整合进处理过程，同时考虑现有技术、实施成本、处理性质/范围/背景/目的及对个人权利的风险。
  - **Art. 25(2) 默认保护**：实施适当的技术和组织措施，确保默认情况下仅处理为实现每个特定目的所必需的个人数据；涉及数据量、处理范围、保存期限和可访问性，尤其默认不因个人数据可被无限期访问、保存或提供给无特定目的的不特定多数人。
  - **Art. 25(3)**：经批准的认证机制（Art. 42）可作为证明合规的要素之一。
  - **关联条款**：Art. 5 处理原则（合法/公平/透明、目的限制、最小化、准确、存储限制、完整性与保密性、问责）；Art. 30 处理活动记录（ROPA）；Art. 35 数据保护影响评估（DPIA）触发场景与内容；Art. 32 处理安全；Art. 44–49 跨境；Art. 15–22 数据主体权利。设计评审应把这些条款落到可检查字段。
- **PBOM 与 CycloneDX 数据组件**：
  - **CycloneDX**（OWASP 开源 BOM 标准，1.5/1.6 支持 `type: "data"` 组件）可用于表达软件/系统中的数据结构：每个 `components[]` 项可声明 `type: "data"`、`name`、`version`、`description`、`properties`、`evidence`、`externalReferences` 等；通过 `properties` 扩展隐私字段（如 `privacy:purpose`、`privacy:lawful_basis`），通过 `metadata` 记录工具/时间，通过 `dependencies` 表达数据依赖关系。BOM 规范字段与校验规则以 CycloneDX 官方 schema/文档核对。
  - **OWASP PBOM 约定**：以数据组件清单表达「系统中存在哪些个人数据/敏感数据、来源与去向、处理目的、保存期限、接收方与跨境、保护措施、责任方」；本卡给出的 `privacy:*` 属性命名属于项目推荐清单（非 CycloneDX schema 强制字段，写卡时核对 OWASP PBOM 与 CycloneDX 文档）。
- **评审对象**：新产品/功能立项、数据流变更、引入第三方 SDK/分析埋点、默认配置（隐私默认开启/关闭）、个保/隐私影响评估触发核对、数据保留策略与权利响应设计。设计评审记录应有版本与审批人，与代码/发布变更关联。

## 权限与前提

- 只读访问设计文档、数据流图、`<PBOM_JSON>`、评审记录 `<PRIVACY_REVIEW_JSONL>`、ROPA/DPIA 索引；不读取真实个人数据、不修改产品配置、不审批 DPIA。
- 不执行会改变系统状态的 CycloneDX/配置工具命令；仅做离线校验。
- 占位符：`<PBOM_JSON>`、`<PRIVACY_REVIEW_JSONL>`、`<OUTPUT_JSON>`、`<SYSTEM_ID>`、`<DATA_ASSET_ID>`、`<PURPOSE>`、`<LAWFUL_BASIS>`、`<RETENTION>`、`<RECIPIENT_ID>`、`<COUNTRY>`、`<DPIA_REF>`、`<OWNER>`、`<VERSION>`、`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>`、`<USER>`。

## 完整命令

1. 校验 CycloneDX 文件格式与数据组件字段（命令形态，按安装的 CycloneDX CLI 版本核对选项）：

```bash
# 调用 CycloneDX CLI 按规范校验 BOM；具体子命令/版本参数以 `cyclonedx-cli validate --help` 为准
cyclonedx-cli validate --input-file <PBOM_JSON> --input-version v1_6 2>&1 | head -n 40
# 若环境未安装 cyclonedx-cli，可用 Python jsonschema 对照官方 JSON Schema 离线校验（离线环境需自备 schema 文件）
# 不存在 schema/工具时至少用 jq 校验 JSON 可解析与 components 类型
jq -e '.components | type == "array"' <PBOM_JSON> >/dev/null && echo "components_ok"
```

2. 用 `jq` 筛查数据组件必填隐私字段（按本卡推荐属性命名；实际字段映射可在命令前调整）：

```bash
# 列出所有 data 组件，并标出缺关键隐私属性的项（只输出组件名与缺失属性名）
jq -r '
  (.components // [])[] | select(.type == "data") |
  (.properties // []) as $props |
  def has($k): any($props[]; .name == $k and ((.value // "") != ""));
  . as $c |
  [ (if has("privacy:purpose") then empty else "privacy:purpose" end),
    (if has("privacy:lawful_basis") then empty else "privacy:lawful_basis" end),
    (if has("privacy:retention") then empty else "privacy:retention" end),
    (if has("privacy:personal_data") then empty else "privacy:personal_data" end),
    (if has("privacy:classification") then empty else "privacy:classification" end),
    (if has("privacy:recipient") then empty else "privacy:recipient" end),
    (if has("privacy:cross_border") then empty else "privacy:cross_border" end)
  ] as $missing |
  select(($missing | length) > 0) |
  [$c.name // "<UNNAMED>", $c.version // "", ($missing | join(","))] | @tsv
' <PBOM_JSON>

# 统计 data 组件数量与按分类分布
jq -r '
  [(.components // [])[] | select(.type == "data")] as $d |
  "data_components=\($d | length)",
  ($d[] | (.properties // [])[] | select(.name == "privacy:classification") | .value)
' <PBOM_JSON> | sort | uniq -c | sort -nr
```

3. 设计评审与默认隐私离线检查脚本。保存为 `<PBOM_CHECK>`，命令 `python <PBOM_CHECK> <PBOM_JSON> <PRIVACY_REVIEW_JSONL> <OUTPUT_JSON>`：

```bash
python3 - <PBOM_JSON> <PRIVACY_REVIEW_JSONL> <OUTPUT_JSON> <<'PY'
# pbom_design_check.py：核对 PBOM 数据组件字段、默认隐私设置、DPIA/跨境关联与评审闭环
import json, sys
from collections import Counter

REQUIRED_ATTRS = (
    "privacy:purpose", "privacy:lawful_basis", "privacy:retention",
    "privacy:personal_data", "privacy:classification", "privacy:recipient",
    "privacy:cross_border",
)
SENSITIVE_LEVELS = ("sensitive", "special_category", "high", "restricted", "pii_sensitive")

def props_to_dict(component):
    out = {}
    for p in component.get("properties", []) or []:
        if isinstance(p, dict) and "name" in p:
            out[str(p["name"])] = p.get("value", "")
    return out

def as_bool(v):
    return str(v).strip().lower() in ("true", "yes", "1", "on", "enabled", "default_on")

def load_jsonl(path):
    rows, bad = [], 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    return rows, bad

def main(pbom_path, review_path, out_path):
    with open(pbom_path, encoding="utf-8") as fh:
        pbom = json.load(fh)
    data_components = [c for c in pbom.get("components", []) if isinstance(c, dict) and c.get("type") == "data"]
    missing_attrs, sensitive_gaps, default_on_without_basis, cross_border_without_ref = [], [], [], []
    data_asset_ids = set()
    for c in data_components:
        name = str(c.get("name", "<UNNAMED>"))
        version = str(c.get("version", ""))
        data_asset_ids.add(name)
        props = props_to_dict(c)
        absent = [k for k in REQUIRED_ATTRS if not str(props.get(k, "")).strip()]
        if absent:
            missing_attrs.append({"asset": name, "version": version, "missing": absent})
        cls = str(props.get("privacy:classification", "")).lower()
        personal = as_bool(props.get("privacy:personal_data", "false"))
        if personal and any(s in cls for s in SENSITIVE_LEVELS):
            # 敏感类别需能证明加密/伪名化/最小化等保护措施字段（推荐属性名可扩展）
            safeguards = " ".join(
                str(props.get(k, "")) for k in (
                    "privacy:encryption", "privacy:pseudonymization",
                    "privacy:access_control", "privacy:safeguards",
                )
            ).strip()
            if not safeguards:
                sensitive_gaps.append({"asset": name, "classification": cls})
        if as_bool(props.get("privacy:default_collection", "false")) and not str(props.get("privacy:lawful_basis", "")).strip():
            default_on_without_basis.append({"asset": name})
        if as_bool(props.get("privacy:cross_border", "false")):
            ref = str(props.get("privacy:transfer_ref", "")).strip()
            if not ref:
                cross_border_without_ref.append({"asset": name})

    reviews, bad_reviews = load_jsonl(review_path)
    open_reviews, no_dpia, dpia_required_candidates, rejected = [], [], [], []
    reviewed_assets = set()
    for r in reviews:
        rid = str(r.get("review_id", "<MISSING_REVIEW_ID>"))
        sid = str(r.get("system_id", "<MISSING_SYSTEM>"))
        asset = str(r.get("data_asset_id", ""))
        if asset:
            reviewed_assets.add(asset)
        state = str(r.get("result", r.get("status", ""))).lower()
        if state in ("open", "pending", "in_review", "draft", ""):
            open_reviews.append({"review_id": rid, "system_id": sid, "result": state or "empty"})
        if state in ("rejected", "closed_rejected", "fail", "failed"):
            rejected.append({"review_id": rid, "system_id": sid})
        # DPIA 触发候选：敏感个人信息、自动化决策/画像、大规模监控、跨境高风险等标记
        trigger = any(as_bool(r.get(k)) for k in (
            "sensitive_personal", "automated_decision", "systematic_monitoring", "large_scale",
        )) or str(r.get("transfer_risk", "")).lower() in ("high", "elevated")
        if trigger and not str(r.get("dpia_ref", "")).strip():
            dpia_required_candidates.append({"review_id": rid, "data_asset_id": asset})
        if as_bool(r.get("default_collection", "false")) and str(r.get("default_opt_in", "")).lower() not in ("true", "yes", "1"):
            default_on_without_basis.append({"review_id": rid, "data_asset_id": asset, "issue": "default_collection_without_opt_in"})

    unreviewed_assets = sorted(data_asset_ids - reviewed_assets)
    result = {
        "pbom": {
            "data_components": len(data_components),
            "missing_required_attrs": missing_attrs[:30],
            "sensitive_without_safeguards": sensitive_gaps[:30],
            "default_on_without_basis": default_on_without_basis[:30],
            "cross_border_without_transfer_ref": cross_border_without_ref[:30],
            "assets_without_design_review": unreviewed_assets[:30],
        },
        "reviews": {
            "rows": len(reviews), "malformed_lines": bad_reviews,
            "open_reviews": open_reviews[:30],
            "dpia_trigger_without_ref": dpia_required_candidates[:30],
            "rejected_reviews": rejected[:30],
        },
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: python pbom_design_check.py <PBOM_JSON> <PRIVACY_REVIEW_JSONL> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2], sys.argv[3])
PY
```

参数就地说明：`privacy:*` 属性名为推荐约定，CycloneDX `properties[].name` 可自定义，落地前应与团队字段字典对齐；`SENSITIVE_LEVELS` 与保护措施字段用于初筛，实际敏感判定按 GDPR Art. 9 特殊类别与适用法域规则核对；`dpia_required_candidates` 仅按常见标记初筛，DPIA 是否强制须按 GDPR Art. 35 与监管清单人工确认。

## 设计评审字段清单

| 维度 | 建议字段（PBOM `properties` 或评审台账） | 检查问题 |
| --- | --- | --- |
| 数据资产 | `data_asset_id`、`name`、`description`、`schema_version`、`owner` | 是否识别字段、类型、粒度与所在系统/表/日志/缓存/备份 |
| 主体与来源 | `data_subjects`、`source`、`collection_method`、`channel`（Web/App/API/SDK） | 从谁收集、直接还是间接、是否含儿童/员工/客户 |
| 目的与合法性 | `privacy:purpose`、`privacy:lawful_basis`、`consent_ref`、`legitimate_interest_assessment_ref` | 目的是否具体、是否与原目的兼容、是否需单独同意 |
| 分类与敏感度 | `privacy:personal_data`、`privacy:classification`、`special_category`、`sensitivity` | 是否个人数据、是否敏感/特殊类别、是否影响重要数据认定 |
| 最小化与默认 | `collection_fields`、`required_fields`、`privacy:default_collection`、`default_opt_in`、`minimization_note` | 默认是否只处理必要数据、是否默认开启追踪/画像、能否关闭 |
| 存储与期限 | `storage_location`、`region`、`retention`、`retention_basis`、`deletion_method`、`backup_retention` | 保存多久、到期删除/匿名化方式、备份与日志副本是否覆盖 |
| 共享与跨境 | `privacy:recipient`、`processor_ref`、`third_party_sharing`、`privacy:cross_border`、`privacy:transfer_ref`、`country` | 接收方、处理者协议、再转移、是否跨境及对应 SCC/ adequacy/评估编号 |
| 权利响应 | `dsar_channels`、`access_export`、`rectification`、`erasure`、`portability`、`objection`、`sla` | 能否查询/导出/更正/删除/撤回同意，是否覆盖备份与衍生数据 |
| 安全措施 | `privacy:encryption`、`privacy:pseudonymization`、`access_control`、`logging_redaction`、`key_management_ref` | 加密与密钥保管、访问最小化、日志是否脱敏 |
| 决策与画像 | `automated_decision`、`profiling`、`human_review`、`explainability_ref` | 是否自动化决策/画像、是否需人工干预与说明 |
| 评估与审批 | `dpia_ref`、`pia_ref`、`roPA_ref`、`reviewer`、`review_date`、`review_result`、`version` | 是否触发 DPIA/ROPA、评审结论与复评周期 |
| 第三方组件 | `sdk_name`、`sdk_version`、`sdk_permissions`、`data_shared_with_sdk`、`sdk_privacy_url` | 第三方 SDK/分析/广告组件收集什么、默认开关与隐私政策 |

## 预期输出或字段样例

CycloneDX PBOM 片段（合成，字段按官方 schema 核对）：

```json
{
  "bomFormat": "CycloneDX",
  "specVersion": "1.6",
  "version": 1,
  "metadata": {"timestamp": "2026-12-24T00:00:00Z", "tools": [{"name": "<TOOL_NAME>", "version": "<VERSION>"}]},
  "components": [
    {
      "type": "data",
      "name": "<DATA_ASSET_ID>",
      "version": "<VERSION>",
      "description": "示例：客户支持工单联系方式（合成占位）",
      "properties": [
        {"name": "privacy:purpose", "value": "<PURPOSE>"},
        {"name": "privacy:lawful_basis", "value": "contract"},
        {"name": "privacy:retention", "value": "24 months after ticket closed"},
        {"name": "privacy:personal_data", "value": "true"},
        {"name": "privacy:classification", "value": "confidential"},
        {"name": "privacy:recipient", "value": "<RECIPIENT_ID>"},
        {"name": "privacy:cross_border", "value": "false"},
        {"name": "privacy:encryption", "value": "AES-256 at rest; TLS 1.2+ in transit"},
        {"name": "privacy:default_collection", "value": "false"}
      ]
    }
  ]
}
```

离线脚本合成输出：

```json
{
  "pbom": {
    "data_components": 12,
    "missing_required_attrs": [
      {"asset": "<DATA_ASSET_ID>", "version": "<VERSION>", "missing": ["privacy:retention", "privacy:cross_border"]}
    ],
    "sensitive_without_safeguards": [
      {"asset": "<DATA_ASSET_ID_2>", "classification": "sensitive"}
    ],
    "default_on_without_basis": [
      {"asset": "<DATA_ASSET_ID_3>"},
      {"review_id": "<REVIEW_ID>", "data_asset_id": "<DATA_ASSET_ID_4>", "issue": "default_collection_without_opt_in"}
    ],
    "cross_border_without_transfer_ref": [
      {"asset": "<DATA_ASSET_ID_5>"}
    ],
    "assets_without_design_review": ["<DATA_ASSET_ID_6>"]
  },
  "reviews": {
    "rows": 10,
    "malformed_lines": 0,
    "open_reviews": [{"review_id": "<REVIEW_ID_2>", "system_id": "<SYSTEM_ID>", "result": "in_review"}],
    "dpia_trigger_without_ref": [{"review_id": "<REVIEW_ID_3>", "data_asset_id": "<DATA_ASSET_ID_7>"}],
    "rejected_reviews": []
  }
}
```

## 失败或空结果判据

- **PBOM 无 `data` 组件或为空**：可能团队尚未建立数据清单、用了其他格式（电子表格/ROPA），或 `type` 字段命名不同；不能据此判断系统无个人数据。应从数据流图、数据库 schema、日志字段、SDK 清单与 ROPA 补建，并把字段映射到 PBOM。
- **`missing_required_attrs`**：CycloneDX 本身不强制 `privacy:*` 属性，缺字段表示清单未覆盖本卡推荐字段，不等于违规；但若涉及敏感数据且评审无法回答目的/期限/接收方，则设计评审不完整，应补录后再审批。字段名不一致（如 `purpose` 而非 `privacy:purpose`）应统一字段字典而非直接判缺失。
- **`sensitive_without_safeguards`**：脚本按分类词与保护字段初筛；实际是否属于 GDPR Art. 9 特殊类别或适用法下敏感个人信息需人工判断，保护措施也可能记录在安全设计文档而非 PBOM，应补充引用。
- **`default_on_without_basis` / 默认隐私**：默认开启收集而无合法性基础或有 opt-out 而非 opt-in 时，需对照 GDPR Art. 25(2) 与 ePrivacy/当地法（同意要求）核对；若合法基础是合同必需或法定义务，需在设计文档说明必要性，不直接定性违规。
- **`cross_border_without_transfer_ref`**：跨境标记为 true 但未关联 transfer_ref，需补 SCC/TIA/adequacy 或中国法路径编号（见 [GDPR 第五章与 SCC 映射](../数据出境/GDPR第五章与SCC映射.md)）。
- **`dpia_trigger_without_ref`**：触发标记来自评审记录字段，可能不全；DPIA 是否强制以 Art. 35 与监管机构列表（如高风险处理清单）人工判断；未登记 dpia_ref 可能是评估在别的系统或未完成，需补齐。
- **`assets_without_design_review`**：未匹配到评审记录的资产名称可能因 ID 命名不一致（PBOM 用资产 ID，评审用系统/表名），先做映射再判断；确实未评审的应排期。
- **权限/工具缺失**：`cyclonedx-cli` 不存在、离线无 schema 或 `jq` 不可用时，只做文本检查并标注「工具不可用未校验 schema」；不得把命令失败当作文件不合规或合规。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| PBOM `<PBOM_JSON>` | `bomFormat`、`specVersion`、`metadata`、`components[].type=data`、`name`、`version`、`description`、`properties[]`（`privacy:*`）、`dependencies` | 数据资产与隐私属性清单，设计评审输入 | 不放真实个人数据值；属性值可含流程/制度编号；版本化纳入变更管理 |
| 设计评审台账 `<PRIVACY_REVIEW_JSONL>` / `<LOG_PATH>` | `review_id`、`system_id`、`pbom_version`、`data_asset_id`、`purpose`、`lawful_basis`、`retention`、`recipient`、`cross_border`、`default_collection`、`default_opt_in`、`sensitive_personal`、`automated_decision`、`dpia_ref`、`reviewer`、`review_result`、`review_date` | 证明隐私设计与默认隐私经过评审与审批 | 评审人与审批分离；变更后需重新评审并更新版本号 |
| 产品/配置变更日志 `<LOG_PATH>` | 默认设置开关变更（`feature_flag`、`default_state`、`sdk_added`、`permission_changed`）、配置版本、操作者、时间 | 发现默认开启收集、SDK 变更绕过评审 | 只记录配置 ID 与前后状态，不记录个人数据；关注非发布窗口变更 |
| ROPA/DPIA 索引 | `roPa_ref`、`dpia_ref`、`risk_level`、`status`、`approval_date`、`next_review` | 关联处理活动记录与影响评估 | 至少保存三年等留存要求按适用法核对；评估结论可附条件 |
| 同意/偏好与撤回审计 | `consent_id`、`subject_hash`、`purpose`、`state`、`timestamp`、`channel`、`withdrawn_at` | 验证默认关闭/opt-in 与撤回响应 | 匿名化/哈希标识，不落明文联系方式；与设计描述一致性检查 |
| 数据保留/删除任务日志 | `job_id`、`data_asset_id`、`retention_rule`、`rows_deleted`、`backup_scope`、`result`、`time` | 验证保存期限与删除设计可执行 | 删除主库不等于备份/日志/衍生表已删；需记录覆盖范围 |

检测规则方向（静态摘录级，未实测）：(1) 新增 `data` 组件或 SDK/字段变更后无对应评审记录即进入发布分支；(2) 默认收集/追踪开关被改为 `true` 且无合法性基础/opt-in 记录；(3) 敏感类别资产被移出 PBOM、分类被降级或删除目的/保存期限属性；(4) 跨境传输标记新增但无 transfer_ref 或 TIA 更新。误报主要来自文档重构、字段命名调整与评审后补录。

## 来源与许可

- GDPR：Regulation (EU) 2016/679 第 5、25、30、32、35、44–49 条，EUR-Lex 官方文本 <https://eur-lex.europa.eu/eli/reg/2016/679/oj>（条款表述与适用条件以现行官方文本核对）。
- OWASP CycloneDX：规范与 schema（<https://cyclonedx.org/specification/overview/>、<https://github.com/CycloneDX/specification>，Apache-2.0；`data` 组件类型与字段以 1.5/1.6 schema 核对）；CycloneDX CLI（<https://github.com/CycloneDX/cyclonedx-cli>，Apache-2.0；子命令与参数按安装版本 `--help` 核对）；OWASP PBOM 相关项目文档（以 OWASP 官方页面为准）。
- 库内关联：[网安法与个保法审计](../检查卡/网安法与个保法审计.md)、[标准合同与影响评估检查卡](../数据出境/标准合同与影响评估检查卡.md)、[GDPR 第五章与 SCC 映射](../数据出境/GDPR第五章与SCC映射.md)、[数据分类分级规则与标签](../数据分类分级/分类分级规则与标签.md)。
- 版本与取得时间：2026-12-24；未读取真实 PBOM/设计文档，未在真实项目执行命令或出具合规结论；GDPR 与 CycloneDX 正文未随库归档，条款与 schema 以官方文本核对。
- 许可：本卡自写正文、字段清单与 Python 脚本采用 MIT；GDPR 按公开法律文本使用；CycloneDX 规范与工具为 Apache-2.0。适用条件：授权范围内的隐私设计评审、PBOM 字段建模与检测规则设计，不构成法律意见或认证结论。
- 证据状态：文档核对
