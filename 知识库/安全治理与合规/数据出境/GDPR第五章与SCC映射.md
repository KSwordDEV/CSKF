# GDPR 第五章与 SCC 映射检查卡

适用系统与版本：涉及 EU/EEA 个人数据向第三国或国际组织传输的个人信息处理者/处理者（控制者），以及作为传输接收方或再传输方的境外主体；依据 Regulation (EU) 2016/679（GDPR）第五章第 44–49 条、Commission Implementing Decision (EU) 2021/914 发布的 2021/914 标准合同条款（SCC，模块一至四）与 EDPB Recommendations 01/2020 实施口径 ｜ 权限与前提：只读核对传输台账、SCC 模块与附件、TIA（传输影响评估）记录、密钥与云区域配置导出；不读取真实个人数据、不代签合同、不调整生产配置 ｜ 完整命令：见 `## 完整命令`（`jq` 核对传输台账与 SCC 模块/附件字段、离线 Python 检查 TIA 补充措施与密钥存放地、AWS Config/CloudTrail 只读核对；含 AWS `REGULATORY_CONTEXT` GDPR 条目样例） ｜ 预期输出或字段样例：传输记录数、缺 SCC 模块或附件缺失数、TIA 未完成/未复评数、密钥不在 EEA 的加密措施候选、补充措施缺失数；合成 JSON 输出 ｜ 失败或空结果判据：台账无记录不代表无传输（可能走 adequacy 或线下合同未入账）；模块选择依赖角色与处理关系，选错模块不等同无效但需整改；TIA「已评估」不等于措施充分；`Partner`/`Principal` 等字段缺失为导出映射问题；SCC 2021/914 条款与附件覆盖须以官方文本核对 ｜ 对应事件与日志字段：传输台账 `<TRANSFER_LEDGER_JSONL>`（`transfer_id`、`exporter_role`、`importer_role`、`module`、`scc_version`、`dpa_id`、`tia_id`、`destination_country`、`adequacy_decision`、`data_categories`、`transfer_purpose`、`key_region`、`encryption_at_rest`、`encryption_in_transit`、`onward_transfers`）；云侧审计：CloudTrail `PutBucketReplication`/`PutBucketEncryption`/`Kms` 事件、AWS Config `ComplianceChangeNotification`（具体事件名与字段写卡时核对）；SCC 附件与 DPA 索引字段 ｜ 来源与许可：GDPR 官方文本（EUR-Lex）、EU 2021/914 SCC 实施决定与附件、EDPB Recommendations 01/2020、AWS 合规模板与 Config 文档；自写脚本与检查表 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-128`，承接同目录 [中国出境制度条款与核对表](中国出境制度条款与核对表.md) 与 [标准合同与影响评估检查卡](标准合同与影响评估检查卡.md)（中国法路径），把 GDPR 第五章第 44–49 条、EU 2021/914 SCC 四个模块与传输影响评估（TIA）落到可检索字段与只读核对命令，并补充 AWS `REGULATORY_CONTEXT` 的 GDPR 条目映射。本卡不构成法律意见，条款、模块适用与附件版本以官方现行文本核对（写卡时核对）。

## 适用系统与版本

- **GDPR 第五章（第 44–49 条）传输规则**：

| 条款 | 主题 | 核对要点（按官方文本核对） |
| --- | --- | --- |
| Art. 44 | 传输的一般原则 | 任何向第三国/国际组织的传输（含再传输）须同时满足第五章条件，且不得降低 GDPR 保护水平 |
| Art. 45 | 基于充分性认定（adequacy decision） | 欧盟委员会认定第三国/地区/部门提供充分保护（如欧盟-美国数据隐私框架、日本、英国、瑞士等现行清单），须核对决定现行有效性与适用范围 |
| Art. 46(1) | 适当保障措施 | 无需充分性认定时可用：具法律约束力且可执行的公权力间文书、2021/914 SCC、有约束力的企业规则（BCR，Art. 47）、行为准则、认证机制等 |
| Art. 46(2) | 适当保障措施的可执行性与救济 | 上述措施须赋予数据主体可执行的、有效的权利与有效法律救济 |
| Art. 48 | 第三国法院/行政机关要求披露 | 第三国法院或行政机构要求控制者/处理者披露或提供个人数据的裁决/决定，仅在基于国际协定（如司法协助条约）时才可承认或执行，不得据此直接传输 |
| Art. 49 | 特定情形减损（derogations） | 明确同意、履行合同必需、重要公共利益、法律诉求、数据主体重大利益、公共登记册等例外；应按官方文本核对严格适用条件，不宜作为常态化传输路径 |

- **2021/914 SCC 模块与主体角色**（Commission Implementing Decision (EU) 2021/914，2021-06-04 通过；适用与条款编号按官方文本核对）：

| 模块 | 主体关系 | 适用场景示例 |
| --- | --- | --- |
| Module 1（C2C） | 控制者 → 控制者 | 两个独立控制者之间共享/传输个人数据（如集团内独立法人共享客户名单） |
| Module 2（C2P） | 控制者 → 处理者 | 委托境外 SaaS/IaaS/外包客服处理个人数据（最常见） |
| Module 3（P2P） | 处理者 → 处理者 | 境内处理者委托境外分包处理者（再委托/子处理者） |
| Module 4（P2C） | 处理者 → 控制者 | 处理者将数据传输回其境外控制者（如境内分支机构处理者向境外总部控制者返回结果） |

- **SCC 条款与附件索引**（条款编号以 2021/914 官方文本核对）：Clause 1 目的与范围；Clause 2 效力；Clause 3 第三方受益人；Clause 4 层次（与其它条款/合同冲突时的优先）；Clause 5 对接条款（docking clause）；Clause 6 传输说明；Clause 7 可选条款与附件；Clause 8 数据保护保障（8.1 目的限制、8.2 透明度、8.3 准确性、8.4 存储限制、8.5 处理安全、8.6 敏感数据、8.7 再传输、8.8 数据主体权利影响、8.9 自动化决策）；Clause 9 子处理者；Clause 10 数据主体权利；Clause 11 救济；Clause 12 责任；Clause 13 赔偿；Clause 14 监管；Clause 15 终止；Clause 16 审计；Clause 17 适用法律；Clause 18 法院选择；Clause 19 管辖地。附件 I（A 缔约方、B 传输说明、C 主管监管机构）、附件 II（技术与组织措施）、附件 III（子处理者清单）必须完整填写，空白附件不能自动视为合规。
- **TIA（Transfer Impact Assessment）与补充措施**：依据 Schrems II 判决（CJEU C-311/18）与 EDPB Recommendations 01/2020（最终版 2021-06-18 通过）：(1) 了解传输与处理链路；(2) 识别所用传输工具（adequacy、SCC、BCR、derogation）；(3) 评估第三国法律与实践（尤其是公权力访问、追索与救济）；(4) 采取补充措施（技术、合同、组织）；(5) 完成程序性步骤（如必要时的授权）；(6) 持续监控与定期复评。**技术补充措施**重点关注密钥存放地与加密实现：密钥由 EEA 内持有/管理、客户自持密钥（BYOK/HYOK）、端到端加密使接收方无法解密、伪名化、拆分处理、机密计算（TEE）等；仅「传输通道加密（TLS）」通常不能对抗接收方或当地机关要求披露，因为接收方持有解密能力。

## 权限与前提

- 只读访问脱敏后的传输台账 `<TRANSFER_LEDGER_JSONL>`、SCC/DPA 索引 `<SCC_LEDGER_JSONL>` 与 TIA 记录 `<TIA_JSONL>`；合同扫描件在受控位置按索引查阅，不复制到普通工单。
- 云配置只读：AWS Config 配置项/合规结果、CloudTrail 事件查询、KMS `describe-key`/`get-key-policy`、S3 `get-bucket-replication`/`get-bucket-encryption`（只读调用）；不调用写接口。
- 不导出真实个人数据；`transfer_id`、`importer_name` 用内部编号；示例国家用 `<COUNTRY>`，不写真实客户或员工信息。
- 占位符：`<TRANSFER_LEDGER_JSONL>`、`<SCC_LEDGER_JSONL>`、`<TIA_JSONL>`、`<OUTPUT_JSON>`、`<TRANSFER_ID>`、`<SCC_ID>`、`<TIA_ID>`、`<COUNTRY>`、`<REGION>`、`<KEY_ID>`、`<AWS_PROFILE>`、`<ACC_ID>`、`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>`、`<USER>`。

## 完整命令

1. 用 `jq` 快速筛查传输台账与 SCC 台账缺少关键字段或模块选型的记录（字段名按实际导出台账核对）：

```bash
# 传输台账：找出无传输依据、依据与路径不匹配、TIA 缺失的记录（仅输出 ID 与原因）
jq -r '
  . as $r |
  (if ($r.transfer_basis // "") == "" then "MISSING_BASIS"
   elif ($r.transfer_basis == "scc" and ($r.scc_id // "") == "") then "SCC_ID_MISSING"
   elif ($r.transfer_basis == "adequacy" and ($r.adequacy_decision // "") == "") then "ADEQUACY_REF_MISSING"
   elif ($r.transfer_basis == "scc" and ($r.tia_id // "") == "") then "TIA_ID_MISSING"
   else empty end) as $why |
  if $why != "" then "\($r.transfer_id // "<MISSING_ID>")\t\($r.transfer_basis // "")\t\($why)" else empty end
' <TRANSFER_LEDGER_JSONL>

# SCC 台账：检查模块、版本、附件与缔约角色字段是否齐全
jq -r '
  select(
    (.module // "") == "" or
    (.scc_version // "") == "" or
    (.exporter_role // "") == "" or
    (.importer_role // "") == "" or
    (.annex_i_complete // false) != true or
    (.annex_ii_complete // false) != true or
    (.annex_iii_complete // true) == false
  ) | [.scc_id, .module, .scc_version, .exporter_role, .importer_role,
       (.annex_i_complete // false), (.annex_ii_complete // false), (.annex_iii_complete // false)] | @tsv
' <SCC_LEDGER_JSONL>
```

参数就地说明：`// ""` 在字段缺失或为 `null` 时回退；`@tsv` 便于表格对齐与人工比对；`annex_iii_complete` 缺省为 `true` 是因为未使用子处理者时附件 III 可为空/不适用，需人工确认。

2. 离线 TIA 与补充措施核对脚本。保存为 `<TIA_CHECK>`，命令 `python <TIA_CHECK> <TRANSFER_LEDGER_JSONL> <SCC_LEDGER_JSONL> <TIA_JSONL> <OUTPUT_JSON>`：

```bash
python3 - <TRANSFER_LEDGER_JSONL> <SCC_LEDGER_JSONL> <TIA_JSONL> <OUTPUT_JSON> <<'PY'
# gdpr_transfer_check.py：离线核对 GDPR 传输依据、模块匹配、TIA 字段与加密密钥存放地
import json, sys
from datetime import date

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

# 角色组合到预期模块的映射：控制者/处理者角色不匹配时给出候选模块，不直接判无效
EXPECTED_MODULE = {
    ("controller", "processor"): "module_2",
    ("controller", "controller"): "module_1",
    ("processor", "processor"): "module_3",
    ("processor", "controller"): "module_4",
}

def main(transfer_path, scc_path, tia_path, out_path):
    transfers, bad_t = load_jsonl(transfer_path)
    sccs, bad_s = load_jsonl(scc_path)
    tias, bad_i = load_jsonl(tia_path)
    scc_idx = {str(s.get("scc_id", "")): s for s in sccs}
    tia_idx = {str(t.get("tia_id", "")): t for t in tias}

    missing_basis, bad_module, scc_missing, tia_missing = [], [], [], []
    key_region_risk, onward_gap, derogation_use = [], [], []
    required_tia = ("tia_id", "assessment_date", "destination_country", "transfer_purpose",
                    "data_categories", "third_country_law", "supplementary_measures",
                    "conclusion", "review_due")
    tia_incomplete, tia_overdue, tia_risk = [], [], []
    today = date.today()

    for tr in transfers:
        tid = str(tr.get("transfer_id", "")) or "<MISSING_ID>"
        basis = str(tr.get("transfer_basis", "")).lower()
        if not basis:
            missing_basis.append(tid)
            continue
        if basis == "derogation":
            derogation_use.append({"transfer_id": tid, "note": tr.get("derogation_article", "")})
        if basis == "scc":
            scc_id = str(tr.get("scc_id", ""))
            scc = scc_idx.get(scc_id)
            if not scc:
                scc_missing.append({"transfer_id": tid, "scc_id": scc_id})
            else:
                pair = (str(tr.get("exporter_role", "")).lower(), str(tr.get("importer_role", "")).lower())
                expected = EXPECTED_MODULE.get(pair)
                actual = str(scc.get("module", "")).lower().replace("-", "_").replace(" ", "_")
                if expected and actual and expected not in actual:
                    bad_module.append({"transfer_id": tid, "module": actual, "expected": expected})
                # 加密补充措施：密钥若由接收方/境外持有，给出复核候选而非直接定性
                if str(tr.get("encryption_at_rest", "")).lower() in ("aes256", "aes-256", "true", "yes"):
                    key_region = str(tr.get("key_region", "")).upper()
                    if key_region and not key_region.startswith(("EU", "EEA")):
                        key_region_risk.append({"transfer_id": tid, "key_region": key_region})
                if tr.get("onward_transfers") is True and not str(scc.get("onward_transfer_clause", "")).strip():
                    onward_gap.append({"transfer_id": tid, "scc_id": scc_id})
            tia_id = str(tr.get("tia_id", ""))
            tia = tia_idx.get(tia_id)
            if not tia:
                tia_missing.append({"transfer_id": tid, "tia_id": tia_id})
            else:
                absent = [k for k in required_tia if tia.get(k) in (None, "", [])]
                if absent:
                    tia_incomplete.append({"tia_id": tia_id, "missing": absent})
                due = str(tia.get("review_due", ""))[:10]
                if due and due < today.isoformat():
                    tia_overdue.append({"tia_id": tia_id, "review_due": due})
                if str(tia.get("conclusion", "")).lower() in ("rejected", "not_adequate", "no"):
                    tia_risk.append({"tia_id": tia_id, "conclusion": tia.get("conclusion")})

    result = {
        "transfers": {"rows": len(transfers), "malformed_lines": bad_t,
                      "missing_basis": missing_basis[:30],
                      "derogation_use": derogation_use[:30],
                      "scc_missing": scc_missing[:30],
                      "module_mismatch_candidates": bad_module[:30],
                      "onward_transfer_clause_gap": onward_gap[:30],
                      "key_region_outside_eea_candidates": key_region_risk[:30],
                      "tia_missing": tia_missing[:30]},
        "scc": {"rows": len(sccs), "malformed_lines": bad_s},
        "tia": {"rows": len(tias), "malformed_lines": bad_i,
                "incomplete": tia_incomplete[:30], "overdue": tia_overdue[:30],
                "non_adequate_conclusion": tia_risk[:30]},
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("usage: python gdpr_transfer_check.py <TRANSFER_LEDGER_JSONL> <SCC_LEDGER_JSONL> <TIA_JSONL> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
PY
```

参数就地说明：`EXPECTED_MODULE` 按主体角色推导模块候选，实际选择还取决于是否受 GDPR 直接约束、是否处理者再委托等（按 2021/914 官方指南核对）；`key_region` 用字符串前缀近似判断 EEA 内外（`EU`/`EEA`），仅作复核线索；`review_due` 日期比较只做 ISO 格式 `YYYY-MM-DD` 字符串比较，时区与格式差异需人工复核。

3. AWS 只读核对（Config/CloudTrail/KMS/S3；按环境替换 `<AWS_PROFILE>`、`<REGION>`、`<KEY_ID>`，只读调用）：

```bash
# 最近 90 天的 S3 复制/加密配置变更与 KMS 密钥轮换相关事件（只输出事件名、时间、区域、主体，不含载荷）
aws cloudtrail lookup-events --profile <AWS_PROFILE> --region <REGION> \
  --lookup-attributes AttributeKey=EventName,AttributeValue=PutBucketReplication \
  --max-results 20 --query 'Events[].{time:EventTime,name:EventName,region:AwsRegion,user:Username}'
aws cloudtrail lookup-events --profile <AWS_PROFILE> --region <REGION> \
  --lookup-attributes AttributeKey=EventName,AttributeValue=PutBucketEncryption \
  --max-results 20 --query 'Events[].{time:EventTime,name:EventName,region:AwsRegion,user:Username}'
# 核对密钥是否启用轮换、密钥归属与策略中的外部主体（只读）
aws kms get-key-rotation-status --profile <AWS_PROFILE> --region <REGION> --key-id <KEY_ID>
aws kms describe-key --profile <AWS_PROFILE> --region <REGION> --key-id <KEY_ID>
aws kms get-key-policy --profile <AWS_PROFILE> --region <REGION> --key-id <KEY_ID> --policy-name default
# Config 合规结果按规则名筛查（需要 Config 已开启；占位符按账号替换）
aws configservice describe-compliance-by-config-rule --profile <AWS_PROFILE> --region <REGION> \
  --compliance-types NON_COMPLIANT --query 'ComplianceByConfigRules[].{rule:ConfigRuleName,type:Compliance.ComplianceType}' \
  --max-items 50
```

4. AWS `REGULATORY_CONTEXT` 的 GDPR 条目样例（项目自写元数据，用于把控制项映射到 AWS Config 托管规则/CloudTrail 事件；规则名和映射关系以 AWS 官方 GDPR 合规页面与 Config 规则文档核对，不复制 AWS 原表）：

```json
{
  "framework": "GDPR",
  "source": "AWS Regulatory Compliance - GDPR（<https://aws.amazon.com/compliance/gdpr-center/>）",
  "version": "2026-12-24 核对",
  "controls": [
    {
      "control_id": "GDPR-Art.32",
      "title": "Security of processing",
      "aws_config_rules": ["encrypted-volumes", "s3-bucket-server-side-encryption-enabled", "rds-storage-encrypted"],
      "cloudtrail_events": ["DisableKeyRotation", "ScheduleKeyDeletion"],
      "evidence": ["Config 合规结果", "KMS 轮换状态", "CloudTrail 事件"]
    },
    {
      "control_id": "GDPR-Art.30",
      "title": "Records of processing activities",
      "aws_config_rules": ["cloudtrail-enabled", "cloud-trail-log-file-validation-enabled"],
      "cloudtrail_events": ["StopLogging", "DeleteTrail"],
      "evidence": ["传输/处理活动台账", "CloudTrail 配置与日志"]
    },
    {
      "control_id": "GDPR-Art.44-49",
      "title": "Transfers of personal data to third countries",
      "aws_config_rules": ["s3-bucket-replication-enabled", "s3-bucket-ssl-requests-only"],
      "cloudtrail_events": ["PutBucketReplication", "PutBucketEncryption"],
      "evidence": ["SCC/TIA 台账", "目标区域与密钥区域配置"]
    }
  ]
}
```

## 预期输出或字段样例

合成台账单行（字段均为占位）：

```json
{"transfer_id":"<TRANSFER_ID>","exporter_role":"controller","importer_role":"processor","module":"module_2","scc_id":"<SCC_ID>","transfer_basis":"scc","tia_id":"<TIA_ID>","destination_country":"<COUNTRY>","data_categories":["contact_info","support_ticket"],"transfer_purpose":"<PURPOSE>","key_region":"EU-west-1","encryption_at_rest":"AES-256","encryption_in_transit":"TLS1.3","onward_transfers":false,"review_due":"2027-06-01"}
```

离线脚本合成输出：

```json
{
  "transfers": {
    "rows": 8,
    "malformed_lines": 0,
    "missing_basis": ["<TRANSFER_ID>"],
    "derogation_use": [{"transfer_id":"<TRANSFER_ID_2>","note":"Art.49(1)(b)"}],
    "scc_missing": [{"transfer_id":"<TRANSFER_ID_3>","scc_id":""}],
    "module_mismatch_candidates": [{"transfer_id":"<TRANSFER_ID_4>","module":"module_1","expected":"module_2"}],
    "onward_transfer_clause_gap": [],
    "key_region_outside_eea_candidates": [{"transfer_id":"<TRANSFER_ID_5>","key_region":"us-east-1"}],
    "tia_missing": [{"transfer_id":"<TRANSFER_ID_6>","tia_id":""}]
  },
  "scc": {"rows": 6, "malformed_lines": 0},
  "tia": {"rows": 6, "malformed_lines": 0,
          "incomplete": [{"tia_id":"<TIA_ID>","missing":["third_country_law"]}],
          "overdue": [{"tia_id":"<TIA_ID_2>","review_due":"2026-01-01"}],
          "non_adequate_conclusion": []}
}
```

判读：`key_region_outside_eea_candidates` 只说明密钥配置不在 EEA 前缀，需要结合是否采用客户自持密钥、是否启用端到端加密以及接收方是否实际持有解密能力复核；若加密密钥和明文访问能力均在境外接收方侧，TLS 通道加密不能作为充分的补充措施。`module_mismatch_candidates` 以角色映射初筛，实际可能因合同链（控制者→处理者→子处理者）存在多份 SCC，需核对合同链每一跳。

## 失败或空结果判据

- **`transfers.rows=0` 或 `scc.rows=0`**：台账未建、未导出或传输走 adequacy/derogation 未入账；不能判定无跨境传输。应从数据流测绘、云区域清单、SaaS 采购合同、DPA/SCC 归档与远程运维通道补全。
- **`missing_basis`**：传输记录没有依据字段，可能是字段未映射（如依据存在合同正文而未登记）或确实缺失；先补台账映射，再核对合同原件，不能直接判定违法传输。
- **`module_mismatch_candidates`**：角色与模块不匹配仅说明需要复核；若出口方受 GDPR 直接约束且属于控制者，Module 1/2 选择取决于接收方是独立控制者还是受其指示的处理者；存在再委托时应同时核对 Clause 9 与 Module 3。SCC 文本、条款编号及附件要求以 2021/914 官方文本为准。
- **`tia_missing` / `incomplete` / `overdue`**：TIA 并非所有情形都强制按同一模板形成独立文件，但若无针对第三国法律与补充措施的评估记录，难以证明 Art. 46 措施在实务中有效；`review_due` 过期表示需复评，不等于传输必须立即停止，应按风险与 EDPB 指引评估是否暂停或补措施。缺失 `third_country_law` 可能只是字段导出未映射，应核对 TIA 原文。
- **`is_adequate` / adequacy 依据**：adequacy decision 可能被部分或全部废止（如 Schrems II 废止 Privacy Shield），必须核对欧盟委员会现行决定清单与适用范围（是否覆盖特定行业或组织），不能沿用旧决定编号。EU-US Data Privacy Framework 等现行机制需核对接收方是否在有效清单内及是否遵守后续要求。
- **Art. 48 与政府调取请求**：若收到第三国机关数据调取要求并已披露，应单独记录请求来源、法律依据、回复内容与通知情况；不能以「SCC 已签」覆盖 Art. 48 的独立限制。
- **权限不足/云只读调用失败**：`AccessDenied`、`UnauthorizedOperation` 或 Config 未开启时，输出为空只代表未观测到，需申请只读权限或在配置账号核对；不得改用写接口或关闭日志。
- **版本差异**：SCC 存在 2010 版（旧指令）与 2021/914 版（GDPR）；2010 版 SCC 的过渡期已结束（按欧盟官方公告核对），若台账中仍有旧版需核对是否已替换并完成 TIA。各云厂商的 GDPR 合规页和 Config 规则名会调整，`REGULATORY_CONTEXT` 映射需定期核对。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| 传输台账 `<TRANSFER_LEDGER_JSONL>` / `<LOG_PATH>` | `transfer_id`、`exporter_role`、`importer_role`、`transfer_basis`、`module`、`scc_id`、`dpa_id`、`tia_id`、`destination_country`、`adequacy_decision`、`data_categories`、`transfer_purpose`、`key_region`、`encryption_at_rest`、`encryption_in_transit`、`onward_transfers` | 证明每笔传输有依据、模块匹配且经过评估 | 不存真实个人数据；合同扫描件放受控位置并以编号索引 |
| SCC/DPA 索引 `<SCC_LEDGER_JSONL>` | `scc_id`、`scc_version`、`module`、`exporter_role`、`importer_role`、`effective_date`、`annex_i_complete`、`annex_ii_complete`、`annex_iii_complete`、`onward_transfer_clause`、`termination_date` | 核对模块、附件完整性与再传输条款 | 附件 II 需写明加密算法、密钥管理与访问控制；附件 III 子处理者变更需更新 |
| TIA 台账 `<TIA_JSONL>` | `tia_id`、`assessment_date`、`destination_country`、`transfer_purpose`、`data_categories`、`third_country_law`、`supplementary_measures`、`conclusion`、`review_due`、`approved_by` | 证明评估了第三国法律与补充措施并定期复评 | 评估结论可附条件（如禁止解密、境内持钥）；保留评估与复评记录 |
| AWS CloudTrail | `PutBucketReplication`、`PutBucketEncryption`、`DeleteBucketReplication`、`PutBucketPolicy`；KMS `DisableKeyRotation`、`ScheduleKeyDeletion`、`CreateGrant`、`PutKeyPolicy` | 核对跨境复制、加密与密钥策略变更 | 事件查询需 `cloudtrail:LookupEvents` 只读权限；字段名以事件 JSON 为准 |
| AWS Config | `ComplianceChangeNotification`、配置项 `configurationItem`（`resourceType`、`resourceId`、`awsRegion`、`configuration`） | 证明加密、日志、密钥合规状态与漂移 | Config 需提前开启并配置规则；规则名与 GDPR 控制项映射以官方页面核对 |
| 云 KMS / 密钥管理 | `key_id`、`key_region`、`key_manager`（CUSTOMER/AWS）、`origin`、`multi_region`、`rotation_enabled`、`policy_principals` | 核对密钥存放地与客户自持能力 | 仅看「服务端加密开启」不足以判断补充措施是否有效；需确认密钥控制权与解密权限归属 |
| 传输/接入审计（应用侧）`<LOG_PATH>` | `time`、`actor`、`recipient_id`、`transfer_basis_id`、`field_set`、`row_count`、`destination_region`、`result` | 核对实际传输范围与登记合同/评估一致 | 日志不记录明文个人数据；跨境传输审计可能需保存 `transfer_basis_id` 关联可回查 SCC/TIA |

规则方向（静态摘录级，未实测）：(1) 传输台账更新为 new region/recipient 但无对应 SCC/TIA 更新（例如 `PutBucketReplication` 新增目标区域后 7 天内未新增或更新台账）；(2) 密钥轮换/删除或策略改为允许境外主体解密的高权限事件（KMS `ScheduleKeyDeletion`、`DisableKeyRotation`、`PutKeyPolicy` 添加 `Principal` 通配或外部账号）；(3) 向无 adequacy 或无 SCC 记录的国家/地区传输（需结合台账，误报可能来自合法 derogation 或转包链）。

## 来源与许可

- 法规与官方文本：Regulation (EU) 2016/679（GDPR）第 44–49 条，EUR-Lex 官方文本（<https://eur-lex.europa.eu/eli/reg/2016/679/oj>，条款编号与适用范围写卡时核对）；Commission Implementing Decision (EU) 2021/914 及其附件（2021-06-04，EUR-Lex <https://eur-lex.europa.eu/eli/dec_impl/2021/914/oj>，SCC 模块、条款编号与附件以官方文本为准）。
- 指南与案例：EDPB Recommendations 01/2020 on measures that supplement transfer tools（最终版 2021-06-18，EDPB 官网 <https://www.edpb.europa.eu/>）；CJEU C-311/18（Schrems II）公开判决要点；欧盟委员会 adequacy decisions 现行清单（以欧盟委员会官网为准，写卡时核对是否包含 EU-US Data Privacy Framework 等最新决定）。
- 云平台资料：AWS GDPR Center 与 AWS Config 托管规则文档、AWS CloudTrail/KMS API 文档（<https://docs.aws.amazon.com/>）；AWS 合规映射表仅作参考，具体规则名、控制项编号和适用区域以 AWS 官方现行文档核对。
- 库内关联：[中国出境制度条款与核对表](中国出境制度条款与核对表.md)、[标准合同与影响评估检查卡](标准合同与影响评估检查卡.md)、[令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)（加密与密钥隔离）、[数据分类分级规则与标签](../数据分类分级/分类分级规则与标签.md)。
- 版本与取得时间：2026-12-24；本卡未取得/未归档 GDPR 与 SCC 原文，未在真实传输或云账号执行命令，条款与附件文本以官方现行文本核对。
- 许可：本卡自写正文、字段模板与 Python 脚本采用 MIT；GDPR、SCC 与 EDPB 文档按各自公开发布条款引用；AWS 文档遵循 AWS 站点许可，未复制原文大段内容。适用条件：授权范围内的跨境合规自查与证据台账设计，不构成法律意见或监管结论。
- 证据状态：静态摘录
