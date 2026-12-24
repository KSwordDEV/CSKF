# SOC 2 与 PCI DSS 4.0.1 证据清单检查卡

适用系统与版本：AICPA Trust Services Criteria（TSC 2017，含 2022 修订的关注点）CC1–CC9（重点 CC6.1、CC7.2）；PCI DSS v4.0.1（2024-06 发布，替代 v4.0；未来生效要求自 2025-03-31 强制，v3.2.1 已于 2024-03-31 退役，具体生效日期与子条款以 PCI SSC 官方文档核对）要求 3、4、10、12 ｜ 权限与前提：只读核对合规证据台账 `<EVIDENCE_JSONL>`、日志留存/索引生命周期配置、持卡人数据（CHD）范围清单、密钥与证书台账、SOC 2 报告与 PCI AOC/SAQ/ROC 摘要；不读取真实 PAN/SAD、不执行 ASV/渗透测试、不修改日志配置 ｜ 完整命令：见 `## 完整命令`（`jq` 筛选证据台账缺失项、离线 Python 证据覆盖与日志留存 12/3 个月检查、CHD/SAD 范围核对、日志留存只读参考命令） ｜ 预期输出或字段样例：证据条目数、缺负责人/期间/证据引用数、SOC 2 CC6.1/CC7.2 证据覆盖、PCI 要求 3/4/10/12 覆盖缺口、日志索引留存月数与立即可用月数、CHD/SAD 存储位置与加密/令牌化状态；合成 JSON 样例 ｜ 失败或空结果判据：证据台账为空不等于无控制（可能证据在审计机构/GRC 平台）；`soc2_type` 为 Type I 只覆盖时点不能证明期间运行有效性；日志留存配置缺失/索引生命周期未开启不能判满足 10.5；`CHD` 字段含 `pan_like` 数据可能为测试数据或误报，需按掩码/范围核对；不把 SOC 2 报告当作 PCI DSS 合规证明或反之 ｜ 对应事件与日志字段：合规证据台账 `<EVIDENCE_JSONL>`（`evidence_id`、`framework`、`control_id`、`evidence_type`、`evidence_ref`、`system_scope`、`period_start`/`period_end`、`collected_at`、`owner`、`status`、`notes`）；日志索引元数据 `<LOG_INDEX_META_JSONL>`（`index`、`source`、`retention_days`、`immediate_available_days`、`immutable`、`pii_or_chd`、`time`）；CHD/SAD 范围台账 `<CHD_SCOPE_JSONL>`（`asset_id`、`system`、`chd_types`、`sad_types`、`storage_location`、`protection`、`encrypted`、`tokenized`、`key_ref`、`confirmed_at`）；相关审计日志：Windows/Linux 登录与配置变更、数据库/对象存储访问、KMS `Decrypt`/`GenerateDataKey`、CloudTrail/Config 事件（字段按各来源文档核对） ｜ 来源与许可：AICPA Trust Services Criteria（TSC 2017/2022 公开摘要，SOC 2 报告样本与指南）、PCI Security Standards Council（PCI DSS v4.0.1 公开文档/摘要，PCI SSC 官网）；NIST SP 800-53/ISO 对照参见本目录其他卡；自写脚本与清单 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-139`，把 SOC 2 信任服务准则（TSC 2017）与 PCI DSS v4.0.1 要求 3/4/10/12 落到可检索证据清单、CHD 范围与日志留存检查。与 [ISO 与 NIST 控制映射](ISO与NIST控制映射.md)、[等保 2.0 与密评检查项](等保2.0与密评检查项.md)、[日志脱敏字段与规则](../Secrets与日志脱敏/日志脱敏字段与规则.md) 衔接。**本卡不构成审计意见、QSA 评估或法律意见**；TSC、PCI DSS 正式文本与子条款编号/生效日期以 AICPA 与 PCI SSC 官方文件核对（写卡时核对）。

## 适用系统与版本

- **AICPA Trust Services Criteria（TSC 2017，2022 修订点）**：
  - 五类准则：安全性（Security，通用准则 Common Criteria CC1–CC9，SOC 2 必经）、可用性（Availability，A1）、处理完整性（Processing Integrity，PI1）、保密性（Confidentiality，C1）、隐私（Privacy，P1–P8）；SOC 2 报告可包含安全 + 选定其他类别。
  - **CC1–CC9 概览**（关注点以 TSC 官方文本核对）：
    - CC1 控制环境（CC1.1–CC1.5：诚信与道德价值、董事会/治理监督、管理层职责、胜任能力、问责）；
    - CC2 信息与沟通（CC2.1–CC2.4）；
    - CC3 风险评估（CC3.1–CC3.4：目标、风险识别、欺诈风险、变更影响）；
    - CC4 监视活动（CC4.1 持续/单独评估、CC4.2 缺陷评估与沟通）；
    - CC5 控制活动（CC5.1–CC5.3）；
    - CC6 逻辑与物理访问控制：**CC6.1**（逻辑访问安全软件、基础设施与架构保护；身份识别/认证与访问权限授予）、CC6.2（注册与授权）、CC6.3（基于角色/最小权限与职责分离）、CC6.4（物理访问限制）、CC6.5（资产处置/停止使用）、CC6.6（边界保护）、CC6.7（传输与移动介质限制/加密）、CC6.8（恶意软件防护）；
    - CC7 系统运行：CC7.1（配置基线与漏洞检测）、**CC7.2**（监视系统组件，检测异常/安全事件并分析）、CC7.3（评估安全事件）、CC7.4（事件响应）、CC7.5（恢复）；
    - CC8 变更管理（CC8.1）；
    - CC9 风险缓解（CC9.1 减轻风险、CC9.2 供应商与业务伙伴风险管理）。
  - **SOC 2 报告要点**：报告由独立 CPA 事务所出具，通常包含系统描述、管理层 Assertion、Trust Services Criteria 描述、审计意见；**Type I** 为某一时点控制设计与实施适当性的意见，**Type II** 为一段期间（常见 6–12 个月，具体由审计约定）控制运行有效性的意见；报告可能含 **CUECs**（Complementary User Entity Controls，需用户实体配合的控制）与 **CSOCs**（Complementary Subservice Organization Controls，分包商控制）、控制例外（exceptions/exception management）。审计期结束到报告日期之间的覆盖空档常用 **bridge letter**（管理层桥接函）说明后续控制未发生重大变化，需核对收函日期与期间。SOC 2 报告是保密文档，通常需 NDA 获取，本卡只使用脱敏摘要/证据编号。
  - **证据设计**：每个控制项需关联「设计证据」（政策、流程图、系统描述）与「运行有效性证据」（期间内抽样：访问评审、工单、日志样本、告警处置、变更审批、备份恢复记录、培训记录等）；证据应能追溯到 `evidence_id`/系统/日期/负责人，抽样区间覆盖整个 Type II 审计期。
- **PCI DSS v4.0.1 要求 3、4、10、12（子条款编号与细节以官方 v4.0.1 文档核对）**：
  - **要求 3（保护存储的账户数据）**：3.1 安全政策与流程；3.2 存储的账户数据最小化与保留/处置（3.2.1 数据保留与处置限制）、**禁止授权后存储 SAD**；3.3 敏感认证数据（SAD）授权后不存储（含处理规则与安全擦除/不可恢复）；3.4 PAN 显示时脱敏（3.4.1 掩码显示、3.4.2 仅授权人员可查看完整 PAN 并记录使用）；3.5 PAN 存储不可读（强密码学、截断、令牌化、单向带盐哈希等）；3.6 保护存储账户数据的加密密钥管理（密钥生成、分发、存储、轮换、销毁，3.6.1 子系统与密钥管理）；3.7 密钥管理政策与流程。
  - **要求 4（开放公共网络传输时使用强密码学保护持卡人数据）**：4.1 安全政策与流程；4.2 PAN 传输使用强密码学与安全协议（4.2.1 强密码学与安全协议；4.2.1.1 受信任密钥/证书清单与到期管理；具体子条款与版本要求核对）。
  - **要求 10（记录并监视对系统组件和持卡人数据的访问）**：10.1 安全政策与流程（日志记录、审查、留存）；10.2 审计日志启用并处于活动状态（覆盖所有系统组件、持卡人数据访问、关键配置/权限变更等，10.2.x 细化）；10.3 记录审计日志（用户标识、事件类型、日期时间、成功/失败、来源、受影响的资源/数据等）；10.4 至少每日审查关键日志与告警（自动告警/人工审查、需有书面过程与记录）；10.5 **审计日志保留至少 12 个月，其中至少最近 3 个月可立即查询/可用**（10.5.1 保留期与 3 个月可立即使用，具体措辞核对）；10.6 时间同步（可靠时间源、时区一致）；10.7 保护审计日志（防修改、删除、篡改；只读/访问控制；备份或 WORM；及时备份至安全位置）。
  - **要求 12（组织政策与计划）**：12.1 信息安全政策（年度评审、管理层批准）；12.2 可接受使用政策（技术使用、员工责任、资产可接受使用）；12.3 针对每项 PCI DSS 要求的风险分析（targeted risk analysis，记录频率/范围/风险等）；12.4 PCI DSS 范围与适用性管理（12.4.1 责任归属、12.4.2 范围验证/至少年度评估等，按官方子条款核对）；12.5 服务提供商/第三方职责（12.5.x 明确承担的要求）；12.6 安全意识培训（入职及年度，12.6.x）；12.7 人员背景/筛选检查（12.7.1 等）；12.8 第三方服务提供商（TPSP）管理（尽调、合同、合规状态监控、AOC 获取、责任矩阵，12.8.x）；12.10 事件响应计划（12.10.x：事件响应计划、演练、通知、取证与记录，具体编号核对）。注：12.9 等编号按 v4.0.1 官方文档核对，本卡不逐一硬编码。
  - **CHD 与 SAD 定义与范围**：
    - **CHD（持卡人数据）**：PAN（主账号）+ 持卡人姓名 + 有效期 + 服务代码；任何存储/传输/处理 CHD 的系统组件均可能进入 CDE（持卡人数据环境）。
    - **SAD（敏感认证数据）**：完整磁条数据/track data、卡验证码（CAV2/CVC2/CVV2/CID）、PIN/PIN 块；**授权后禁止存储 SAD**（即使加密也不允许，除非满足极窄例外与流程，按标准核对）。
    - **范围缩减**：令牌化（tokenization）、P2PE（点对点加密，经 PCI SSC 批准方案）、PAN 截断/掩码、网络分段（segmentation）、业务/数据流最小化；注意日志、备份、错误报告、缓存、消息队列、邮件、客服工单、录音、数据库副本、第三方 SaaS 都可能落入范围。范围最终以 QSA/内部评估与 `12.4` 范围文档为准。
  - **评估方式与证据**：PCI DSS v4.0.1 有 SAQ（自评问卷，按商户/服务商类型）、ROC（Report on Compliance，QSA 出具）、AOC（Attestation of Compliance）；ASV 外部扫描（按 v4.0.1 要求频率，写卡时核对）、内部/外部渗透测试（要求 11）；quarterly ASV scans 与年度合规评估周期需与证据日期核对。SOC 2 与 PCI DSS 可共享日志/访问控制/加密证据，但控制目标与样本期间/抽样口径不同，需分别映射与验证。

## 权限与前提

- 只读访问脱敏证据台账 `<EVIDENCE_JSONL>`、日志索引生命周期导出 `<LOG_INDEX_META_JSONL>`、CHD/SAD 范围清单 `<CHD_SCOPE_JSONL>`、SOC 2 报告摘要/桥接函、PCI AOC/SAQ/ROC 摘要与 TPSP AOC 索引；不读取真实 PAN/SAD 或生产持卡人数据，不执行 ASV 扫描、渗透测试或修改日志/加密配置。
- 证据文件放受控目录 `<EVID_DIR>`；对外报告使用证据编号与计数，不附原始 PAN、卡号示例应避免使用真实 BIN 范围（可用占位符 `<PAN>`/掩码 `****-****-****-1234`）。
- 占位符：`<EVIDENCE_JSONL>`、`<LOG_INDEX_META_JSONL>`、`<CHD_SCOPE_JSONL>`、`<OUTPUT_JSON>`、`<EVID_DIR>`、`<EVIDENCE_ID>`、`<CONTROL_ID>`、`<SYSTEM_ID>`、`<INDEX_NAME>`、`<PERIOD_START>`、`<PERIOD_END>`、`<KEY_REF>`、`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>`、`<USER>`。

## 完整命令

1. 用 `jq` 快速筛选证据台账中缺字段、状态未完成或不在审计期的条目：

```bash
# 缺关键字段（负责人/证据引用/期间）或状态为 gap/open 的条目
jq -c '
  select(
    (.evidence_ref // "") == "" or (.owner // "") == "" or (.collected_at // "") == "" or
    ((.status // "") | test("^(gap|open|pending|missing)$";"i"))
  ) | {evidence_id, framework, control_id, evidence_type, evidence_ref, owner, collected_at, status}
' <EVIDENCE_JSONL>

# 按框架与控制项统计证据条数与状态（仅计数）
jq -r '[.framework // "", .control_id // "", (.status // "unknown")] | @tsv' <EVIDENCE_JSONL> \
  | sort | uniq -c | sort -nr | head -n 60

# 重点查看 SOC 2 CC6.1/CC7.2 与 PCI 要求 3/4/10/12 的证据
jq -c '
  select(
    ((.framework // "") | test("soc ?2";"i")) and ((.control_id // "") | test("CC6\\.1|CC7\\.2"))
    or ((.framework // "") | test("pci";"i")) and ((.control_id // "") | test("^3(\\.|$)|^4(\\.|$)|^10(\\.|$)|^12(\\.|$)"))
  ) | {evidence_id, framework, control_id, evidence_type, evidence_ref, period_start, period_end, owner, status}
' <EVIDENCE_JSONL>
```

2. 离线检查证据覆盖、审计期匹配、日志 12/3 留存与 CHD/SAD 范围。保存为 `<COMPLIANCE_EVIDENCE_CHECK>`，命令 `python <COMPLIANCE_EVIDENCE_CHECK> <EVIDENCE_JSONL> <LOG_INDEX_META_JSONL> <CHD_SCOPE_JSONL> <OUTPUT_JSON>`：

```bash
python3 - <EVIDENCE_JSONL> <LOG_INDEX_META_JSONL> <CHD_SCOPE_JSONL> <OUTPUT_JSON> <<'PY'
# soc2_pci_evidence_check.py：离线核对 SOC2/PCI 证据台账、日志 10.5 留存、CHD/SAD 范围与加密线索
import json, sys
from datetime import datetime, date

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

def pd(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except Exception:
        return None

# PCI 要求 3/4/10/12 与 SOC2 重点控制项需要证据覆盖（按一级要求编号近似匹配）
REQUIRED_PCI = ("3", "4", "10", "12")
REQUIRED_SOC2 = ("CC6.1", "CC7.2")
EVIDENCE_REQUIRED_FIELDS = ("evidence_id", "framework", "control_id", "evidence_type",
                            "evidence_ref", "owner", "collected_at")
SOC2_RUN_EVIDENCE_TYPES = ("log", "ticket", "sample", "review", "report", "config", "screenshot", "alert")

def main(ev_path, log_path, chd_path, out_path):
    ev, bad_ev = load_jsonl(ev_path)
    logs, bad_log = load_jsonl(log_path)
    chd, bad_chd = load_jsonl(chd_path)

    incomplete_ev, soc2_cov, pci_cov = [], {c: 0 for c in REQUIRED_SOC2}, {r: 0 for r in REQUIRED_PCI}
    period_issue, design_only, status_gaps = [], [], []
    for r in ev:
        eid = str(r.get("evidence_id", "<MISSING_EVIDENCE_ID>"))
        absent = [k for k in EVIDENCE_REQUIRED_FIELDS if not str(r.get(k, "")).strip()]
        if absent:
            incomplete_ev.append({"evidence_id": eid, "missing": absent})
        st = str(r.get("status", "")).lower()
        if st in ("gap", "open", "pending", "missing", "not_met"):
            status_gaps.append({"evidence_id": eid, "framework": r.get("framework"), "control_id": r.get("control_id")})
        fw = str(r.get("framework", "")).lower()
        cid = str(r.get("control_id", ""))
        if "soc" in fw:
            for c in REQUIRED_SOC2:
                if cid.upper().startswith(c.upper()):
                    soc2_cov[c] += 1
        if "pci" in fw:
            head = cid.strip().split(".")[0]
            if head in pci_cov:
                pci_cov[head] += 1
        ps, pe = pd(r.get("period_start")), pd(r.get("period_end"))
        ca = pd(r.get("collected_at"))
        # Type II 期间证据应在 period 内；Type I 为时点证据，不按期间区间判
        soc2_type = str(r.get("soc2_type", "")).lower()
        if ps and pe and ca and not (ps <= ca <= pe) and "type ii" in soc2_type:
            period_issue.append({"evidence_id": eid, "collected_at": r.get("collected_at"),
                                 "period_start": r.get("period_start"), "period_end": r.get("period_end")})
        if str(r.get("evidence_type", "")).lower() in ("policy", "design", "diagram"):
            design_only.append(eid)

    # PCI 10.5：日志索引保留 >= 12 个月，且最近至少 3 个月可立即查询/可用
    log_gaps, log_chd = [], []
    for l in logs:
        idx = str(l.get("index", l.get("name", "<INDEX>")))
        ret = l.get("retention_days")
        imm = l.get("immediate_available_days", l.get("hot_days"))
        if not isinstance(ret, (int, float)) or ret < 365:
            log_gaps.append({"index": idx, "issue": "retention_lt_365d", "retention_days": ret})
        if not isinstance(imm, (int, float)) or imm < 90:
            log_gaps.append({"index": idx, "issue": "immediate_available_lt_90d", "immediate_available_days": imm})
        if str(l.get("pii_or_chd", "")).lower() in ("true", "yes", "1") and not str(l.get("redacted", "")).lower() in ("true", "yes", "1"):
            log_chd.append({"index": idx, "issue": "contains_chd_or_pii_without_redaction", "redacted": l.get("redacted")})

    # CHD/SAD 范围核对：SAD 不应存储；PAN 存储应不可读（加密/令牌化/截断/哈希）
    sad_storage, pan_unprotected, masked_only = [], [], []
    for c in chd:
        aid = str(c.get("asset_id", "<MISSING_ASSET>"))
        sad = c.get("sad_types") or []
        if (isinstance(sad, list) and len(sad) > 0) and str(c.get("sad_stored", "")).lower() in ("true", "yes", "1"):
            sad_storage.append({"asset_id": aid, "sad_types": sad})
        pan = str(c.get("pan_storage", c.get("stores_pan", ""))).lower() in ("true", "yes", "1")
        prot = str(c.get("protection", c.get("pan_protection", ""))).lower()
        if pan and not any(k in prot for k in ("encrypt", "token", "truncat", "hash", "p2pe", "none")):
            pan_unprotected.append({"asset_id": aid, "protection": prot})
        if pan and "mask" in prot and "encrypt" not in prot and "token" not in prot and "hash" not in prot:
            masked_only.append({"asset_id": aid, "issue": "masking_alone_not_encryption_for_storage"})
        if str(c.get("encrypted", "")).lower() in ("false", "no", "0") and pan:
            pan_unprotected.append({"asset_id": aid, "issue": "encrypted_false"})

    type_totals = {}
    for r in ev:
        ft = str(r.get("soc2_type", "") or r.get("report_type", "") or "").lower()
        if ft:
            type_totals[ft] = type_totals.get(ft, 0) + 1

    result = {
        "evidence": {
            "rows": len(ev), "malformed_lines": bad_ev,
            "incomplete_metadata": incomplete_ev[:30],
            "status_gaps": status_gaps[:30],
            "soc2_required_coverage": soc2_cov,
            "soc2_design_only_evidence_count": len(design_only),
            "soc2_type_distribution": type_totals,
            "type_ii_evidence_outside_period": period_issue[:30],
            "pci_required_coverage": pci_cov,
        },
        "logs_10_5": {
            "rows": len(logs), "malformed_lines": bad_log,
            "retention_or_immediate_gaps": log_gaps[:40],
            "chd_pii_without_redaction": log_chd[:30],
        },
        "chd_scope": {
            "rows": len(chd), "malformed_lines": bad_chd,
            "sad_stored_violations": sad_storage[:30],
            "pan_storage_without_protection": pan_unprotected[:30],
            "masking_only_candidates": masked_only[:30],
        },
        "note": "coverage counts show evidence records only; effectiveness requires audit sampling and QSA/CPA judgment",
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("usage: python soc2_pci_evidence_check.py <EVIDENCE_JSONL> <LOG_INDEX_META_JSONL> <CHD_SCOPE_JSONL> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
PY
```

参数就地说明：`retention_days >= 365` 与 `immediate_available_days >= 90` 是对 PCI DSS 10.5「至少 12 个月保留、最近至少 3 个月可立即查询」的近似落地（以官方要求与审计口径为准，按月/自然月计量方式按 QSA 核对）；PCI 控制项覆盖按一级要求前缀 `3`/`4`/`10`/`12` 近似匹配，实际要求覆盖需按子条款核对；`sad_stored`/`pan_storage` 字段为范围台账约定字段，来源系统字段不同时先做字段映射；`protection` 仅按关键字初筛，不能替代加密配置与密钥管理证据。

3. 日志与事件证据只读参考命令（与要求 10 及 CC7.2 对应，按环境选用；输出放 `<EVID_DIR>` 并脱敏）：

```bash
# Linux：auditd 状态、日志目录权限、最早/最新记录与时间同步（只读）
auditctl -s 2>/dev/null; auditctl -l 2>/dev/null | head -n 20
stat -c '%a %U:%G %n' /var/log /var/log/audit 2>/dev/null
timedatectl show -p Timezone -p NTPSynchronized -p NTP 2>/dev/null
find /var/log/audit -maxdepth 1 -type f -printf '%TY-%Tm-%Td %p\n' 2>/dev/null | sort | head -n 5

# Windows：审核策略、事件通道保留（maxSize/retention）与时间同步（只读）
auditpol /get /category:*
foreach ($n in @('Security','System','Application')) { "=== $n ==="; wevtutil gl $n }
w32tm /query /status

# 云/日志平台：只读查看索引生命周期或保留策略（以实际平台 API/CLI 核对，不修改配置）
# 例：Elasticsearch ILM 策略字段 phases.hot/warm/cold/delete.min_age；S3 Object Lock/版本保留；SIEM 租户 retention
```

## SOC 2 与 PCI DSS 4.0.1 证据清单（自写模板）

| 证据编号占位 | 框架/控制项示例 | 证据内容 | 类型与抽样期间 | 备注/判据 |
| --- | --- | --- | --- | --- |
| `<EVIDENCE_ID>` | SOC 2 CC6.1 | 逻辑访问控制：账号生命周期（入职/转岗/离职）、MFA/SSO 配置、最小权限与角色矩阵、特权访问审批、季度访问评审记录 | 配置导出 + 期间全部/抽样评审（Type II 覆盖审计期） | 需含系统范围 `<SYSTEM_ID>`、评审人/日期、异常跟进；仅政策文档为设计证据不够 |
| `<EVIDENCE_ID>` | SOC 2 CC7.2 | 监视与异常检测：SIEM/EDR 告警规则清单、监控覆盖资产、告警处置工单样本（含严重告警响应时间）、异常访问/配置漂移告警 | 规则导出 + 期间告警工单抽样 + 告警处置记录 | 关注未处置/漏报、规则变更审批；与 CC7.3/CC7.4 关联 |
| `<EVIDENCE_ID>` | PCI DSS 要求 3 | 存储的账户数据最小化、保留与处置记录；SAD 禁止存储扫描/验证；PAN 掩码截图/配置；PAN 不可读（加密/令牌化/截断/哈希）配置与密钥管理证据 | 数据流/范围文档 + 配置导出 + 样本（不暴露真实 PAN） | 如使用令牌化/加密需提供密钥管理（3.6/3.7）证据；备份/日志/缓存也在范围内 |
| `<EVIDENCE_ID>` | PCI DSS 要求 4 | 开放公共网络传输 PAN 的强密码学配置（TLS 版本/套件、证书清单与到期管理）、传输路径图、证书与密钥轮换记录 | 网关/负载均衡/应用配置导出 + 证书台账 | 旧协议（SSL/TLS1.0/1.1 等弱配置）为常见失败；证书清单需完整覆盖外部/内部端点范围 |
| `<EVIDENCE_ID>` | PCI DSS 要求 10 | 审计日志启用与覆盖（登录、持卡人数据访问、权限/配置变更、日志自身访问）、日志字段完整性、每日审查记录、自动告警记录、日志留存 12 个月/近 3 个月可立即查询证据、时间同步、日志保护/备份与 WORM | 配置导出 + 日志样本 + 审查记录 + 索引生命周期导出 | 10.5 留存是高频失败点；只读检查不改变日志；时间同步与时区核对 |
| `<EVIDENCE_ID>` | PCI DSS 要求 12 | 信息安全政策年度评审与批准、可接受使用政策确认、目标风险分析（12.3）、范围与责任矩阵（12.4）、服务提供商清单/AOC/合同（12.5/12.8）、安全意识培训记录（12.6）、人员筛选（12.7）、事件响应计划/演练/通知（12.10） | 制度文件 + 审批记录 + 培训/背景调查记录 + 演练报告 + 范围文档 | 范围文档需覆盖 CDE/连接系统/安全影响系统；TPSP AOC 有效期与责任矩阵要匹配 |
| `<EVIDENCE_ID>` | 共享证据（日志/加密/变更/备份） | 日志平台留存与访问控制、KMS/HSM 密钥轮换、变更管理（CC8.1/PCI 变更流程）、备份恢复演练记录、漏洞/ASV/渗透测试报告摘要 | 配置 + 工单样本 + 报告编号 + 日期 | 可复用于 SOC 2 与 PCI，但抽样期间/标准不同；报告敏感内容按 NDA 与脱敏处理 |

## 预期输出或字段样例

证据台账合成单行：

```json
{"evidence_id":"<EVIDENCE_ID>","framework":"SOC 2","control_id":"CC6.1","soc2_type":"Type II","evidence_type":"review","evidence_ref":"<EVID_REF>","system_scope":"<SYSTEM_ID>","period_start":"2026-01-01","period_end":"2026-12-31","collected_at":"2026-12-15","owner":"<OWNER>","status":"collected","notes":"quarterly access review + MFA config"}
```

日志索引元数据合成单行：

```json
{"index":"<INDEX_NAME>","source":"auth+app+db","retention_days":395,"immediate_available_days":120,"immutable":true,"pii_or_chd":true,"redacted":true,"time":"2026-12-24T00:00:00Z"}
```

CHD/SAD 范围合成单行：

```json
{"asset_id":"<ASSET_ID>","system":"<SYSTEM_ID>","chd_types":["pan","cardholder_name"],"sad_types":[],"sad_stored":false,"pan_storage":true,"protection":"tokenization+aes-256","encrypted":true,"key_ref":"<KEY_REF>","storage_location":"<REGION>","confirmed_at":"2026-12-01"}
```

离线脚本合成输出：

```json
{
  "evidence": {
    "rows": 42,
    "malformed_lines": 0,
    "incomplete_metadata": [{"evidence_id":"<EVIDENCE_ID_2>","missing":["owner","evidence_ref"]}],
    "status_gaps": [{"evidence_id":"<EVIDENCE_ID_3>","framework":"PCI DSS","control_id":"10.5"}],
    "soc2_required_coverage": {"CC6.1": 3, "CC7.2": 2},
    "soc2_design_only_evidence_count": 5,
    "soc2_type_distribution": {"type ii": 36, "type i": 2},
    "type_ii_evidence_outside_period": [{"evidence_id":"<EVIDENCE_ID_4>","collected_at":"2025-12-20","period_start":"2026-01-01","period_end":"2026-12-31"}],
    "pci_required_coverage": {"3": 4, "4": 2, "10": 6, "12": 8}
  },
  "logs_10_5": {
    "rows": 5, "malformed_lines": 0,
    "retention_or_immediate_gaps": [{"index":"<INDEX_NAME_2>","issue":"immediate_available_lt_90d","immediate_available_days":30}],
    "chd_pii_without_redaction": [{"index":"<INDEX_NAME_3>","issue":"contains_chd_or_pii_without_redaction","redacted":false}]
  },
  "chd_scope": {
    "rows": 7, "malformed_lines": 0,
    "sad_stored_violations": [{"asset_id":"<ASSET_ID_2>","sad_types":["cvv2"]}],
    "pan_storage_without_protection": [{"asset_id":"<ASSET_ID_3>","protection":"plaintext"}],
    "masking_only_candidates": [{"asset_id":"<ASSET_ID_4>","issue":"masking_alone_not_encryption_for_storage"}]
  },
  "note": "coverage counts show evidence records only; effectiveness requires audit sampling and QSA/CPA judgment"
}
```

判读：`soc2_design_only_evidence_count` 高于运行证据说明 Type II 期间运行有效性证据不足；`type_ii_evidence_outside_period` 只是日期检查，需结合审计样本期间确认是否跨期。`retention_or_immediate_gaps` 直接对应 PCI 10.5 常见发现：保留总时长 < 12 个月或近期日志不可即时查询；`chd_pii_without_redaction` 提示日志/索引可能含 CHD 或大量 PII 且未脱敏，应核实范围与脱敏（见 [日志脱敏字段与规则](../Secrets与日志脱敏/日志脱敏字段与规则.md)）。`sad_stored_violations` 与 `pan_storage_without_protection` 是高优先级范围/存储问题，需立即核实是否真实 CHD/SAD 并停止未授权存储（变更与事件流程内处理）。

## 失败或空结果判据

- **证据台账为空/`rows=0`**：可能证据在 GRC/审计机构平台未导出、框架字段名不同或尚未建立统一证据库；空结果不能认定无控制。先核对导出范围与字段映射，按框架补最小证据索引。
- **SOC 2 Type I 与 Type II 混用**：`soc2_type_distribution` 中出现 Type I 记录只能证明某一时点设计与实施；若合同或客户要求 Type II，需补齐期间运行证据；`bridge letter` 只能覆盖审计期后至报告日/指定日期的变化声明，不能替代期间审计。报告有例外（exceptions/qualified opinion）需核对整改与补偿控制，不能只看「无保留意见」摘要。
- **CUEC/CSOC 未落实**：SOC 2 报告常将部分控制依赖用户实体（CUEC）或分包商（CSOC），使用方需核对这些控制是否由自己/分包商执行（如访问评审、日志留存、加密配置）；仅拿到报告不等于自身合规，也不代表云服务商覆盖所有控制。
- **PCI 范围文档缺失或过窄**：未识别 CDE、连接系统、影响安全的系统、备份/日志/缓存/第三方 SaaS 会导致范围遗漏；`CHD_SCOPE_JSONL` 中无记录或 `confirmed_at` 过期需重新做数据流测绘与范围确认（12.4）。`masking_only_candidates` 提示仅显示掩码但存储未加密/令牌化，需核对 3.5 对不可读存储的要求；`sad_stored_violations=true` 属高风险，需核实是否真为 SAD 并立即按流程处理（注意某些系统字段命名/测试数据可能误标）。
- **日志留存 10.5**：`retention_days < 365` 或 `immediate_available_days < 90` 可能来自索引生命周期（ILM/冷存储归档不可即时查询）或备份策略缺失；「已备份到冷存储 12 个月」不等于最近 3 个月可立即查询，也不等于日志未被篡改；同时核对 10.6 时间同步与 10.7 保护。`<LOG_INDEX_META_JSONL>` 为空可能未导出索引信息，需从日志平台/云服务补证。
- **控制项覆盖计数为 0**：`soc2_required_coverage` 或 `pci_required_coverage` 为 0 可能是字段命名（framework 写作 `SOC2 Type II`/`PCI-DSS`）或 control_id 带前缀导致前缀匹配失败；先规范字段与映射再判断缺口。覆盖数只代表有证据记录，不代表审计师/QSA 已认可或样本充分。
- **版本与评估方式差异**：PCI DSS v4.0.1 与 v4.0/v3.2.1 的子条款、未来生效要求与评估要求不同（v4.0.1 为现行版本，具体生效日期按 PCI SSC 公告核对）；SAQ 类型与适用条件、ASV 扫描与渗透测试频率/范围（要求 11）、ROC/AOC 要求按商户/服务商级别核对。SOC 2 TSC 2017 与 2022 修订点（修订关注点）表述可能不同，需按报告采用的准则版本核对。
- **权限不足或敏感输出**：无法访问日志索引元数据/证据系统时输出为空只代表未观测；不得为取证而导出真实 PAN/SAD、完整日志原值或把报告全文上传公开仓库。云审计 `AccessDenied` 时记录未核实项。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| 证据台账 `<EVIDENCE_JSONL>` / `<LOG_PATH>` | `evidence_id`、`framework`、`control_id`、`soc2_type`/`report_type`、`evidence_type`、`evidence_ref`、`system_scope`、`period_start`/`period_end`、`collected_at`、`owner`、`status`、`notes` | 控制项→证据索引、抽样期间与整改跟踪 | 证据引用编号指向受控目录证据；报告/截图脱敏；不存真实 PAN/SAD 或密钥 |
| 日志索引元数据 `<LOG_INDEX_META_JSONL>` | `index`/`name`、`source`、`retention_days`、`immediate_available_days`/`hot_days`、`immutable`、`pii_or_chd`、`redacted`、`time` | 核对 PCI 10.5 保留 12 个月/近 3 个月可查、日志保护与脱敏 | 保留策略变更需变更记录；冷归档可查性要实测（在授权测试环境）而非只看配置文本 |
| CHD/SAD 范围台账 `<CHD_SCOPE_JSONL>` | `asset_id`、`system`、`chd_types`、`sad_types`、`sad_stored`、`pan_storage`、`protection`、`encrypted`、`key_ref`、`storage_location`、`confirmed_at` | 识别 CHD 存储位置、SAD 禁存与 PAN 保护方式、范围验证 | 不记录真实 PAN/SAD；测试数据需标注并隔离；范围需覆盖备份/日志/缓存/第三方 |
| 主机与访问日志（要求 10、CC6.1/CC7.2）`<LOG_PATH>`/`<EVENT_ID>` | Linux auditd/journald/syslog、Windows Security/System（4624/4625/4688/4720/4732/1102/104 等，详见 [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)）；数据库/对象存储访问日志、特权操作日志 | 记录用户访问、权限变更、持卡人数据访问与日志自身访问；支持每日审查与告警 | 日志中不得存 PAN/SAD，必要时掩码/令牌化；时间同步（10.6）；日志保护（10.7）与备份/WORM |
| 密钥/加密审计 `<KEY_REF>` / `<LOG_PATH>` | KMS `GenerateDataKey`/`Decrypt`/`Encrypt`/`ReEncrypt`/`RotateKey`/`EnableKeyRotation`/`DisableKeyRotation`/`ScheduleKeyDeletion`/`PutKeyPolicy`；HSM/证书管理审计 | 证明要求 3/4 的加密与密钥管理（3.6/3.7）及传输加密有效性 | 云事件名按云文档核对；证书清单/到期（4.2.1.1）与密钥轮换证据需保留 |
| 安全事件与告警（CC7.2/CC7.3/CC7.4、PCI 10.4/12.10） | 告警规则 ID、触发时间、主体/资源、严重级别、处置工单、响应/恢复时间线、通知记录 | 证明异常检测、事件分析与响应过程 | 日志与工单关联；事件通知/报告留证；演练报告与真实事件分开记录 |
| 第三方与供应链（CC9.2、PCI 12.5/12.8） | TPSP 清单、AOC 有效期、责任矩阵、合同条款、尽调与持续监控记录 | 证明服务提供商管理与责任划分 | AOC 可能过期或范围不含所使用服务；AOC 不等同 ROC 全文，敏感材料按 NDA 管理 |

规则方向（静态摘录级，未实测）：(1) 证据台账中出现 `status=gap/open` 或 Type II 期间证据超出审计期、关键控制（CC6.1/CC7.2、PCI 3/4/10/12）无运行证据；(2) 日志索引保留策略变更导致总留存 < 365 天或近期可查 < 90 天，或含 CHD/PII 索引未脱敏/权限放宽；(3) 存储位置发现未申报 PAN/SAD（DLP/扫描/数据分类标记，需区分测试数据与占位）；(4) 弱 TLS/证书临近过期、KMS 密钥轮换关闭/计划删除、日志审查中断或告警长期未处置；(5) 人员/培训/背景调查/事件演练超期未完成或第三方 AOC 过期。误报来源：测试数据/掩码误识别、保留策略在途调整、审计期前后样本、应急事件豁免与补偿控制；检测结论需人工复核并按审计/QSA 口径确认。

## 来源与许可

- AICPA：Trust Services Criteria（TSC 2017，含 2022 修订关注点）与 SOC 2 报告指南、SOC 2 报告样例说明（<https://www.aicpa-cima.com/topic/audit-assurance/audit-and-assurance-greater-than-soc-2>，AICPA 网站条款；TSC 完整文本与报告样例需通过 AICPA/授权渠道获取，本库未归档正文；控制项目标与编号以官方 TSC 文档核对）。
- PCI SSC：PCI DSS v4.0.1（2024-06 发布，<https://www.pcisecuritystandards.org/document_library/>；要求 3/4/10/12、子条款、未来生效要求、SAQ/ROC/AOC 模板与 ASV/渗透测试要求以官方文档为准；PCI DSS 文档使用受 PCI SSC 条款约束，本卡只引用公开要求主题，未复制标准原文）。
- 定义衔接：CHD/SAD 定义、范围与要求 3/4/10/12 部分参考 PCI SSC 公开 Glossary/文档；SOC 2 的 CUEC/CSOC、Type I/II、bridge letter 为行业实践概念，具体以报告与审计机构要求为准。
- 库内关联：[ISO 与 NIST 控制映射](ISO与NIST控制映射.md)、[等保 2.0 与密评检查项](等保2.0与密评检查项.md)、[国内法规条款映射](国内法规条款映射.md)、[日志脱敏字段与规则](../Secrets与日志脱敏/日志脱敏字段与规则.md)、[Vault 机制与审计事件](../Secrets与日志脱敏/Vault机制与审计事件.md)、[令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)。
- 版本与取得时间：2026-12-24；未获取 SOC 2 报告样本/PCI DSS 正文、未执行真实审计或 QSA 评估、未读取真实证据/日志；TSC 与 PCI DSS 版本、子条款编号与生效时间写卡时按官方现行文档核对。
- 许可：本卡自写正文、证据模板与 Python 脚本采用 MIT；AICPA TSC/SOC 2 与 PCI SSC 文档遵守各自许可/条款，未复制原文。适用条件：授权范围内合规证据整理、自查与检测规则设计，不构成审计意见或 PCI DSS 合规认定。
- 证据状态：静态摘录
