# STIX 2.1 数据模型机制与结构校验（SDO/SRO/SCO/Marking/Bundle）

适用系统与版本：OASIS STIX Version 2.1（CS01 2020-03-10 与后续 OASIS Standard 版，具体发布版次以 `docs.oasis-open.org/cti/stix/v2.1/` 现行页面核对）；本机纯 Python 标准库离线校验 ｜ 权限与前提：只读读取本地 `.json` bundle 文件；脚本只解析 JSON 与校验引用，不执行 pattern 代码、不联网 ｜ 完整命令：见 `## 完整命令`（Python 标准库 bundle 结构/ID/ref/TLP/Indicator 校验脚本 + 本地 ATT&CK 子集包装核对） ｜ 预期输出或字段样例：对象类型计数、缺失字段、断引用（dangling ref）、非 2.1 `spec_version`、时间倒置与 TLP 值错误清单 ｜ 失败或空结果判据：`bundle` 顶层本身没有 `spec_version`；`objects` 为空或仅是抽取包装 JSON（非标准 bundle）不能直接报“标准 bundle 通过”；Marking 只约束分发不证明对象可信 ｜ 对应事件与日志字段：STIX 对象字段 `type`、`spec_version`、`id`、`created`、`modified`、`created_by_ref`、`revoked`、`labels`、`confidence`、`object_marking_refs`、`external_references`；运行期采集日志 `<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：OASIS CTI TC STIX 2.1 规范（公开标准文档）与库内 `attack-stix-data`（Apache-2.0，ATT&CK 商标与版权按 MITRE 条款）；自写说明与脚本 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本文对应防守条目 `B-DEEP-145`（规范机制长文 + 结构校验），与 [TAXII 2.1 传输机制](TAXII2.1传输机制.md)、[STIX 2.1 检测转换配置拆解](STIX2.1检测转换配置拆解.md) 配套；下游规则转换见后者。本文未复制 OASIS 规范全文，机制描述为中文自写，精确 schema 与属性约束以 OASIS JSON Schema 与规范文本为准。

## 适用系统与版本

- **STIX 2.1**：Structured Threat Information Expression，OASIS Cyber Threat Intelligence（CTI）Technical Committee 标准；序列化载体为 JSON（UTF-8）。STIX 2.0 的 `spec_version` 为 `"2.0"`，STIX 2.1 为 `"2.1"`；同一份 bundle 内混入 `"2.0"` 与 `"2.1"` 对象会导致校验/解析异常。
- **STIX 2.1 相对 2.0 的主要结构变化**（按规范机制核对）：
  - `spec_version` 成为显式属性（2.0 顶层 bundle 无对象级 `spec_version` 统一要求）；
  - 新增 SDO：`grouping`、`infrastructure`、`location`、`malware-analysis`、`note`、`opinion`（`report` 在 2.1 仍保留）；
  - 新增 SCO 引用机制与 SCO 扩展：SCO 在 `observed-data.objects` 中以**字符串键数字（如 `"0"`、`"1"`）内嵌为字典**，SCO 之间通过引用属性指向同一 `objects` 字典里的 key（如 `process` 的 `binary_ref` 指向某 `file` SCO 的 key `"0"`，而不是指向 STIX `id`！）；`observed-data` 用 `first_observed`、`last_observed`、`number_observed`（三者在 2.1 为必填或关键属性，精确必填清单以 schema 核对，`number_observed` 为必填整数 ≥1）；
  - TLP 标记定义 `definition.tlp` 小写枚举：`clear`、`green`、`amber`、`amber+strict`、`red`（旧 `white` 是历史值，新数据用 `clear`）；
  - 引入 `x_*` 自定义属性命名空间规则（自定义属性以 `x_` 开头或自定义对象 `x-...`）与 `granular_markings`（对对象内指定 JSON 指针路径打标记）和 `object_marking_refs`（对整个对象打标记）。

## 权限与前提

- 只读读取 `<BUNDLE_JSON>`（标准 STIX bundle JSON 文件）或本地 `attack-stix-data` 子集文件；脚本只用 Python 3 标准库 `json`/`uuid`/`re`/`sys`，不需要安装 `stix2` 包、不访问网络。
- 若使用第三方 Python 库做严格 schema 校验，可在隔离 venv 中使用固定版本 `stix2`（如 `stix2` 3.x，具体补丁版本写卡时以离线包元数据核对）执行 `stix2.parse(...)`；本卡自带脚本只做结构性自检，**不能替代官方 JSON Schema 全量校验**。
- 占位符：`<BUNDLE_JSON>`、`<OUTPUT_JSON>`、`<UUID>`、`<DOMAIN>`、`<TARGET_IP>`、`<SHA256>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 核心构件：SDO、SRO、SCO、Bundle、Collection 与 Marking

### 1. Bundle（容器，不是普通 SDO）

标准 Bundle 是一个 JSON 对象：
- `type` 固定 `"bundle"`；
- `id` 形如 `"bundle--<UUID>"`（UUID 用 `<UUID>` 占位，实例为合法 UUIDv4 字符串）；
- `objects` 为非空或可为空的 STIX 对象数组（规范允许空数组与否按 schema 核对，工程上要求非空更实用）。

**重要边界**：`bundle` **没有** `spec_version`、`created`、`modified`、`object_marking_refs` 这些普通 STIX 对象顶层属性（bundle 本身的版本由内部对象的 `spec_version` 决定）；把 bundle 再包一层放进另一个 bundle 的 `objects` 里是非规范做法。

### 2. SDO（STIX Domain Objects，领域对象）与通用属性

常见 2.1 SDO 类型（非穷举）：`attack-pattern`、`campaign`、`course-of-action`、`identity`、`indicator`、`infrastructure`、`intrusion-set`、`location`、`malware`、`malware-analysis`、`note`、`observed-data`、`opinion`、`report`、`threat-actor`、`tool`、`vulnerability`、`grouping`、`x-mitre-*`（自定义命名空间）。

SDO 通用属性（“SDO 共有”不等于每个属性都必填）：
- **必填/核心**：`type`、`spec_version`（`"2.1"`）、`id`（`"<type>--<UUID>"`，前缀必须与 `type` 完全一致）、`created`、`modified`（UTC ISO-8601 时间戳，规范常精确到毫秒如 `2026-12-24T08:00:00.000Z`，且 `modified >= created`）；`created_by_ref`（指向 `identity` 对象 id）可选但强烈建议填。
- **版本与生命周期**：`revoked`（布尔，默认 false；表示该对象作废被废弃）、`labels`（开放标签字符串数组）、`confidence`（0–100 整数，0–100 为 STIX 规范 0–100 量程；注意与概率分布解释分开）、`lang`（语言代码）。
- **标记与出处**：`object_marking_refs`（Marking Definition id 数组，标识全对象访问/共享约束）、`granular_markings`（对特定属性路径打标记的对象数组，属性 `selectors`/`marking_ref`）、`external_references`（数组，每项含 `source_name`，可选 `url`、`external_id`、`description`）。
- **特定 SDO 的时间/状态字段**：
  - `indicator`：`name`/`description`/`indicator_types`（如 `malicious-activity`、`suspicious-activity`、`benign`、`unknown` 等 vocabulary 值）、`pattern`（STIX Patterning 或其他 pattern 语法字符串）、`pattern_type`（如 `stix`；还有 `yara`、`sigma`、`pcre`、`snort`/`suricata` 等受 vocabulary 约束值，写卡时核对）、`pattern_version`（可选，patterning 版本如 `"2.1"`）、`valid_from`（生效时间）、`valid_until`（可选失效时间，若存在必须晚于 `valid_from`）。`indicator_types` 为必填属性（以 schema 核对）。
  - `observed-data`：`first_observed`、`last_observed`、`number_observed`、`objects`（SCO 字典，见下）；在 2.1 中 `first_observed`/`last_observed`/`number_observed`/`objects` 均为核心字段（精确必填以 JSON schema 核对）。

### 3. SRO（STIX Relationship Objects，关系对象）

STIX 2.1 有 3 类 SRO：
1. `relationship`（通用关系）：
   - 关键字段：`relationship_type`（字符串，如 `indicates` 表示 Indicator 指示某 Malware、`attributed-to` 归因、`uses` 使用、`targets` 针对、`delivers` 投递、`mitigates` 缓解、`related-to` 泛化关联等）、`source_ref`、`target_ref`（**两者必须是其他 STIX 对象的 `id`，不是嵌入对象副本**）。
   - 通用属性同 SDO：`spec_version`、`created`、`modified`、`created_by_ref` 等。SRO 不能嵌套指向另一个 SRO 来造链（引用目标类型限制按规范核对）。
2. `sighting`（观测事件/情报命中记录，不是简单 relationship）：
   - 专用字段：`sighting_of_ref`（指向被观测对象的 id，**不叫 `source_ref`**）、可选 `observed_data_refs`（指向 `observed-data` id 数组）、`where_sighted_refs`（指向 `identity`/`location` id）、`count`（观测次数整数）、`first_seen`/`last_seen`（起止时间）。
   - 常见混淆：把 Sighting 写成 `source_ref`/`target_ref` 会变成普通 relationship；校验脚本应单独检查 SRO 子类型。
3. `opinion` 虽是 SRO 还是 SDO？—— **Opinion 在 STIX 2.1 中属于 SDO**（它有 `opinion` 字段 `strongly-disagree`/`disagree`/`neutral`/`agree`/`strongly-agree` 与 `object_refs` 指向被评价对象 id 列表），不要误归为 SRO。

### 4. SCO（STIX Cyber Observable Objects，网络可观测对象）与 Observed Data

常见 SCO：`ipv4-addr`（`value`）、`ipv6-addr`、`domain-name`（`value`）、`url`（`value`）、`email-addr`、`file`（`name`、`hashes` 如 `{"SHA-256": "<SHA256>"}`）、`directory`、`process`（`name`、`command_line`、`binary_ref`）、`network-traffic`（`src_ref`、`dst_ref`、`src_port`、`dst_port`、`protocols` 如 `["tcp"]`）。

- SCO **不是** SDO：通常没有 `id`/`created`/`modified`（在 `observed-data` 内嵌上下文中 SCO 以字典 key 标识，在独立 SRO/扩展引用场景另有规则，写卡时核对）；也不要给内嵌 SCO 塞 `created`/`spec_version` 造成非规范字段。
- **内嵌 SCO 引用示例**：`observed-data.objects` 为 `{"0": {...}, "1": {...}}`，若 `"0"` 是 `process` 且其 `binary_ref: "1"`，表示该进程的映像文件是 `"1"` 这个 `file` SCO。引用目标不在同一 `objects` 字典 key 集合内即为断引用（脚本会检查 `*_ref` 且值为纯数字的情况；指向外部 STIX id 的字段则检查 bundle 内 `id` 集合或声明的外部引用白名单）。

### 5. Marking Definition（标记定义）

```json
{
  "type": "marking-definition",
  "spec_version": "2.1",
  "id": "marking-definition--11111111-1111-4111-8111-111111111111",
  "created": "2026-01-01T00:00:00.000Z",
  "definition_type": "tlp",
  "definition": { "tlp": "amber+strict" }
}
```

（`id` 中 UUID 为合成示例值。）`definition_type` 常见为 `tlp` 或 `statement`（后者 `definition: {"statement": "<文本>"}`）；TLP marking 对象的 `tlp` 值为小写 `clear`/`green`/`amber`/`amber+strict`/`red`。下游消费方若只认 `object_marking_refs` 不认 `granular_markings`，可能漏掉细粒度限制——工程分发时优先用对象级 `object_marking_refs`。

### 6. Collection 与库内 `attack-stix-data` 子集说明

- **标准 STIX 2.1 SDO 列表中没有通用的 `collection` 类型**。ATT&CK 官方 STIX 数据集使用自定义元对象 **`x-mitre-collection`**（自定义 `x-` 类型）来表达一个数据集集合及其版本元数据（其版本/发布信息字段以具体 bundle 中的对象字段为准，写卡时核对）。
- 库内已有本地子集 [enterprise-techniques-subset.json](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/enterprise-techniques-subset.json)（说明与许可见同目录 [README.md](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/README.md) 与 [LICENSE.txt](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/LICENSE.txt)）：经核对它是本项目抽取包装 JSON，顶层键为 `note`、`selection`、`object_count`、`objects`，**外层不是 `type: "bundle"`**；其 `objects` 数组元素为 `spec_version: "2.1"` 的 `attack-pattern` SDO。把它交给要求标准 Bundle 的工具前，应包装为：

```python
# 把库内抽取包装 JSON 的 objects 字段包装成标准 STIX bundle（不修改原文件，写到输出路径）
import json, sys
src = json.load(open(sys.argv[1], encoding="utf-8"))
bundle = {
    "type": "bundle",
    "id": "bundle--33333333-3333-4333-8333-333333333333",  # 合成固定示例 UUID，正式导出时可用 uuid.uuid4()
    "objects": src["objects"],
}
json.dump(bundle, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
```

## 完整命令

离线结构自检脚本（保存为 `<STIX_CHECK_SCRIPT>`，执行 `python <STIX_CHECK_SCRIPT> <BUNDLE_JSON> <OUTPUT_JSON>`；不校验完整 JSON Schema 正则所有分支，主要抓最常见工程断链与版本错误）：

```python
# stix_structure_check.py：STIX 2.1 bundle 常见结构错误自检（标准库，只读）
import json, re, sys
from collections import Counter

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
TLP_VALUES = {"clear", "green", "amber", "amber+strict", "red"}
# 这些 *_ref 在部分对象里指向同一 observed-data.objects 的内嵌数字键，不能按 bundle id 检查
EMBEDDED_KEY_RE = re.compile(r"^[0-9]+$")

data = json.load(open(sys.argv[1], encoding="utf-8"))
errors, warnings = [], []

if not isinstance(data, dict) or data.get("type") != "bundle":
    errors.append("top_level_not_bundle: wrap objects into {type:'bundle', id:'bundle--<uuid>', objects:[...]} first")
    objects = data.get("objects", []) if isinstance(data, dict) else []
else:
    bid = data.get("id", "")
    if not bid.startswith("bundle--") or not UUID_RE.match(bid.split("--", 1)[1]):
        errors.append("invalid_bundle_id_format")
    for forbidden in ("spec_version", "created", "modified"):
        if forbidden in data:
            warnings.append(f"bundle_has_nonstandard_top_field:{forbidden}")
    objects = data.get("objects") or []

if not isinstance(objects, list):
    errors.append("objects_not_array")
    objects = []

by_id = {}
type_counts = Counter()
for idx, obj in enumerate(objects):
    label = f"objects[{idx}]"
    if not isinstance(obj, dict):
        errors.append(label + ": not_object"); continue
    t, oid = obj.get("type"), obj.get("id", "")
    type_counts[t] += 1
    if not t or "--" not in oid or not UUID_RE.match(oid.split("--", 1)[1]):
        errors.append(f"{label}: bad_id {oid}")
        continue
    if oid.split("--", 1)[0] != t:
        errors.append(f"{label}: id_prefix_mismatch {oid} vs type {t}")
    if oid in by_id:
        # STIX 同一 id 多版本需用 modified 区分版本对象，裸 id 重复也可能是同版重复；此处提示警告
        warnings.append(f"duplicate_id_in_bundle:{oid}")
    by_id[oid] = obj
    if t == "marking-definition":
        if obj.get("definition_type") == "tlp":
            v = (obj.get("definition") or {}).get("tlp")
            if v not in TLP_VALUES:
                errors.append(f"{oid}: invalid_tlp_value {v}")
        continue
    if t.startswith("x-mitre-collection"):
        continue  # 自定义 collection 元对象字段单独按上游约定核对
    if obj.get("spec_version") != "2.1":
        errors.append(f"{oid}: spec_version={obj.get('spec_version')} expected 2.1")
    for req in ("created", "modified"):
        if req not in obj and t not in ("sighting",):  # 部分扩展对象另论；常规 SDO/SRO 必填
            if t not in ("note",): errors.append(f"{oid}: missing_{req}")
    # created <= modified 检查（字符串 ISO-8601 UTC 同精度可直接比，异格式建议用 datetime 解析）
    if obj.get("created") and obj.get("modified") and obj["modified"] < obj["created"]:
        errors.append(f"{oid}: modified_before_created")
    if t == "relationship":
        for ref_key in ("source_ref", "target_ref"):
            if ref_key not in obj:
                errors.append(f"{oid}: missing_{ref_key}")
    if t == "sighting" and "sighting_of_ref" not in obj:
        errors.append(f"{oid}: missing_sighting_of_ref")
    if t == "indicator":
        for req in ("pattern", "pattern_type", "valid_from", "indicator_types"):
            if not obj.get(req):
                errors.append(f"{oid}: indicator_missing_{req}")
        vu = obj.get("valid_until")
        if vu and obj.get("valid_from") and vu <= obj["valid_from"]:
            errors.append(f"{oid}: valid_until_not_after_valid_from")
    if t == "observed-data":
        o = obj.get("objects")
        if not isinstance(o, dict) or not o:
            errors.append(f"{oid}: observed_data_objects_invalid")
        else:
            # 检查内嵌 SCO 的字典 key 引用（如 binary_ref: "0"）
            for k, sco in o.items():
                if not isinstance(sco, dict): continue
                for fk, fv in sco.items():
                    if fk.endswith("_ref") and isinstance(fv, str) and EMBEDDED_KEY_RE.match(fv) and fv not in o:
                        errors.append(f"{oid}: broken_embedded_ref {k}.{fk}={fv}")

# 跨对象引用完整性检查（仅查指向 STIX id 形态 <type>--<uuid> 的引用字段）
REF_VALUE_RE = re.compile(r"^[a-z0-9-]+--[0-9a-fA-F-]{36}$")
def walk_refs(node, path, oid):
    if isinstance(node, dict):
        for k, v in node.items():
            walk_refs(v, f"{path}.{k}", oid)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk_refs(v, f"{path}[{i}]", oid)
    elif isinstance(node, str) and REF_VALUE_RE.match(node):
        if node not in by_id:
            # 引用外部未打包对象在实践中常见；仅对 created_by_ref / object_marking_refs 报 error，其余 warning
            sev = "dangling_ref_required" if any(k in path for k in ("created_by_ref", "object_marking_refs", "definition_type")) else "external_or_missing_ref"
            warnings.append(f"{oid}: {sev} at {path} -> {node}")

for oid, obj in by_id.items():
    walk_refs(obj, oid, oid)

report = {"bundle_objects": len(objects), "type_counts": dict(type_counts), "errors": errors, "warnings": warnings[:200]}
json.dump(report, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({"objects": len(objects), "errors": len(errors), "warnings": len(warnings)}, ensure_ascii=False))
```

可选严格 schema 校验（若离线环境已有 `stix2` Python 包）：

```bash
python -c "import sys, stix2; b=stix2.parse(open(sys.argv[1], encoding='utf-8').read(), version='2.1'); print('parsed objects:', len(b.objects))" '<BUNDLE_JSON>'
```

## 预期输出或字段样例

合成合规 bundle 片段（`id` 全为合成 UUID）：

```json
{
  "type": "bundle",
  "id": "bundle--aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  "objects": [
    {
      "type": "marking-definition",
      "spec_version": "2.1",
      "id": "marking-definition--11111111-1111-4111-8111-111111111111",
      "created": "2026-01-01T00:00:00.000Z",
      "definition_type": "tlp",
      "definition": { "tlp": "green" }
    },
    {
      "type": "indicator",
      "spec_version": "2.1",
      "id": "indicator--22222222-2222-4222-8222-222222222222",
      "created": "2026-12-20T00:00:00.000Z",
      "modified": "2026-12-20T00:00:00.000Z",
      "name": "合成 C2 域名指标",
      "pattern": "[domain-name:value = '<DOMAIN>']",
      "pattern_type": "stix",
      "indicator_types": ["malicious-activity"],
      "valid_from": "2026-12-20T00:00:00.000Z",
      "valid_until": "2027-03-20T00:00:00.000Z",
      "object_marking_refs": ["marking-definition--11111111-1111-4111-8111-111111111111"]
    }
  ]
}
```

正常自检标准输出：`{"objects": 2, "errors": 0, "warnings": 0}`。若把该 indicator 的 `id` 前缀写成 `malware--...`，脚本产生 `id_prefix_mismatch` error；若 `pattern` 为空，产生 `indicator_missing_pattern` error。

## 失败或空结果判据

- 报 `top_level_not_bundle`：输入可能是单条 SDO（直接是 `{"type":"indicator",...}`）或库内抽取包装（带 `note`/`selection`），需先按上文包装成 `bundle`；单条对象可用 `{"type":"bundle","id":"bundle--<UUID>","objects":[ <OBJ> ]}` 包装后再验。
- `duplicate_id_in_bundle` 警告：STIX 对象更新采用**同一 `id` 新 `modified`** 的版本化方式，同一 bundle 含同 `id` 不同 `modified` 属于多版本对象共存（消费方取最新 `modified`），但若 `modified` 也相同才是重复副本。
- `created_by_ref` 指向未包含在 bundle 中的 `identity--...`：实践中很多导出 bundle 不带身份对象副本，脚本将其放进 `warnings` 而不是阻断 error；但若严格离线包要求自包含，应补对应 identity。
- `python -m json.tool <BUNDLE_JSON>` 报错（BOM、尾逗号、单引号）：说明不是合法 JSON，先修编码（UTF-8 无 BOM）与 JSON 语法，勿用正则强改字符串内容。
- 自写脚本 `errors=0` **不等于**完全符合 OASIS schema（例如正则 pattern 语法错误、枚举 vocabulary 越界、自定义属性未以 `x_` 开头都可能漏检），关键上线前用官方 schema 或 `stix2` 库复验。

## 对应事件与日志字段

- STIX 对象关键可检索字段：`type`、`spec_version`、`id`、`created`、`modified`、`created_by_ref`、`revoked`、`labels`、`confidence`、`object_marking_refs`、`granular_markings`、`external_references[].source_name`、`external_references[].external_id`。
- `indicator`：`name`、`pattern`、`pattern_type`、`pattern_version`、`indicator_types`、`valid_from`、`valid_until`。
- `observed-data`：`first_observed`、`last_observed`、`number_observed`、`objects`（内嵌 SCO key）。
- `sighting`（SRO）：`sighting_of_ref`、`observed_data_refs`、`where_sighted_refs`、`count`、`first_seen`、`last_seen`。
- 处理流水运行日志（`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对）：`ts`、`bundle_id`、`source`、`objects_total`、`objects_valid`、`objects_rejected`、`error_codes`（合成数组）、`parser_version`。异常关注方向：单批次 `objects_rejected/objects_total` 突然飙升（上游 schema 变更或恶意构造畸形包）、`object_marking_refs` 被剥离（分发时去掉了 TLP 标记）。

## 来源与许可

- OASIS STIX Version 2.1 规范（OASIS CTI Technical Committee）：CS01 地址 <https://docs.oasis-open.org/cti/stix/v2.1/cs01/stix-v2.1-cs01.html>，OASIS Standard 现行目录 <https://docs.oasis-open.org/cti/stix/v2.1/>（Standard 版与最新勘误以该目录核对）；版本 `2.1`（CS01 2020-03-10 及后续标准版）；OASIS IPR / 标准文档使用条款（OASIS 标准文本公开提供，遵循 OASIS IPR Policy 与非断言条款），本文仅自写概述与合成示例；取得 2026-12-24。
- OASIS STIX 2.1 JSON Schemas（官方 schema 仓库/发布附件，<https://github.com/oasis-open/cti-stix2-json-schemas> 为社区常用官方镜像入口，写卡时核对官方发布页链接）；许可按仓库声明（BSD-3-Clause 等，写卡时核对）；取得 2026-12-24。
- OASIS `cti-python-stix2`（Python `stix2` 库）：<https://github.com/oasis-open/cti-python-stix2>（BSD-3-Clause 许可按仓库 LICENSE 核对），版本 `3.x`（写卡时核对）；取得 2026-12-24。
- MITRE ATT&CK STIX 数据子集（库内 [enterprise-techniques-subset.json](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/enterprise-techniques-subset.json)、[README.md](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/README.md)、[LICENSE.txt](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/LICENSE.txt)）：ATT&CK 数据版权归 MITRE，许可按 `LICENSE.txt`（Apache-2.0 与 MITRE ATT&CK 商标条款核对）；本卡引用合成 `<DOMAIN>` 占位，不复制攻击者基础设施；取得 2026-12-24。
- 本卡中文正文、校验脚本与合成 fixture 为项目自写，许可 MIT；取得 2026-12-24。

证据状态：文档核对（结构字段对照 OASIS STIX 2.1 公开规范模型与库内静态 JSON 文件核对；未连接 TAXII 服务器，未在靶场执行完整 schema 工具链）。
