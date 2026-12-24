# 国际隐私与韧性法规通报与漏洞处置核对卡（HIPAA/GDPR/NIS2/DORA/CRA）

适用系统与版本：适用 HIPAA Security Rule（45 CFR Part 164 Subpart C）、Breach Notification Rule（45 CFR Part 164 Subpart D）、GDPR（Regulation (EU) 2016/679）、NIS2（Directive (EU) 2022/2555）及其实施条例、DORA（Regulation (EU) 2022/2554）及其授权条例、CRA（Regulation (EU) 2024/2847）的法域；法规正文未随库归档，条号与起算点须按官方现行文本核对 ｜ 权限与前提：只读访问事件时间线台账、通报记录与漏洞处置台账；不访问真实 PHI/个人明细、不对外发送通报、不出具法律意见 ｜ 完整命令：见 `## 完整命令`（离线 Python 通报 SLA 台账核对脚本 + 只读字段检查） ｜ 预期输出或字段样例：每起事件在各法规下的触发判定、起算时间、法定截止时间、已通报延迟小时数与逾期布尔值的合成 JSON ｜ 失败或空结果判据：无通报记录不等于不需通报；`aware_at` 缺失时不能判合规；台账时间未统一为 UTC 会算错 72h/24h 窗口；法规生效过渡期按适用日期核对 ｜ 对应事件与日志字段：`<INCIDENT_LEDGER_CSV>`（`incident_id`、`regime`、`event_type`、`detected_at`、`aware_at`、`classified_at`、`metric_type`、`metric_value`、`notified_at`、`authority`）；SIEM 侧 `<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：eCFR、HHS、EUR-Lex、FIRST/官方公开法规索引及库内 AWS `REGULATORY_CONTEXT.md` 静态摘录校核；自写脚本与矩阵 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-140`（`静态摘录`），校核库内 [AWS REGULATORY_CONTEXT.md](../../检测响应/云事件响应/AWS事件响应预案与Athena查询-aws-samples/原文/REGULATORY_CONTEXT.md) 的通报矩阵，并与 [GDPR 第五章与 SCC 映射](../数据出境/GDPR第五章与SCC映射.md)、[国内法规条款映射](国内法规条款映射.md) 衔接。**本卡不构成法律意见**；通报前由法务/隐私负责人/当地主管机关规则确认管辖、门槛与时效。文中法规正文未归档，所有条款主题为概述，正式核对以官方文本为准。

## 适用系统与版本

- **HIPAA**：适用于受规制实体（Covered Entity）与业务伙伴（Business Associate, BA）。Security Rule 在 45 CFR Part 164 Subpart C（§164.308 行政保障、§164.312 技术保障、§164.314 组织要求等）；泄露通报在 **Subpart D（§§164.400–414）**，不要把 §164.314 当作通报条款。Security Rule 修订提案与最终生效状态以 eCFR 现行文本核对。
- **GDPR**：适用于欧盟/欧洲经济区及域外适用对象（Art.3）。Art.5 处理原则、Art.6 合法性基础、Art.32 处理安全、Art.33 向监管机构通报、Art.34 向数据主体通报、Art.35 数据保护影响评估（DPIA）；通报一站式机制见 Art.56（lead supervisory authority，细节按文本核对）。
- **NIS2**：Directive (EU) 2022/2555，适用于 essential 与 important entities（范围按 Annex I/II 与各成员国转化法核对）；Art.21 网络安全风险管理措施，Art.23 事件报告义务；报告技术细节另见 Commission Implementing Regulation (EU) 2024/2690（适用范围与日期写卡时核对），且各成员国转化立法可能有额外格式要求。
- **DORA**：Regulation (EU) 2022/2554，自 2025-01-17 起适用（写卡时核对）。Art.5–15 属于 ICT 风险管理章节；**事件报告框架在 Art.17–23（Art.19–21 重大 ICT 相关事件报告），具体时限在补充授权条例（RTS on incident reporting）中**，ICT 第三方风险管理在 Art.28–30，数字运营韧性测试与 TLPT 在 Art.24–27。
- **CRA**：Regulation (EU) 2024/2847（Cyber Resilience Act），针对带数字元素产品（products with digital elements）。2024-12-10 生效；按公开生效条款概述：**Art.14（通报义务）及开源软件管理者相关通报条款自 2026-09-11 起适用**，主体义务自 **2027-12-11** 起适用（具体例外条款与日期以 EUR-Lex Art.71 核对；截至本卡取得日 2026-12-24，若该适用日期核对无误，Art.14 通报义务已生效）。

## 权限与前提

- 只读访问离线事件台账 `<INCIDENT_LEDGER_CSV>`、通报回执目录 `<RECEIPT_DIR>` 与漏洞处置台账 `<VULN_LEDGER_CSV>`；台账只写事件编号、分类与时间点，不写患者姓名、病历号、完整个人身份号码或凭据。
- 时间字段统一 ISO 8601 带时区（如 `2026-12-24T08:00:00Z`）；区分四个时间点：系统首次可观测时间 `detected_at`、团队合理确认发生泄露/重大事件的时间 `aware_at`、分类为重大的时间 `classified_at`、监管提交回执时间 `notified_at`。
- 占位符：`<INCIDENT_LEDGER_CSV>`、`<VULN_LEDGER_CSV>`、`<OUTPUT_JSON>`、`<RECEIPT_DIR>`、`<LOG_PATH>`、`<EVENT_ID>`、`<DOMAIN>`、`<TARGET_IP>`、`<USER>`、`<HOSTNAME>`。

## 核心条款与安全控制映射

| 法规与条款 | 核心要求（概述，条文以官方文本核对） | 对应日志/技术证据 |
| --- | --- | --- |
| HIPAA §164.308(a)(1) | 安全管理流程：风险评估、风险管理、违规处罚政策、**信息系统活动审查**（audit log 审查机制） | 风险评估报告版本、ePHI 系统审计日志审查记录、告警处置工单 |
| HIPAA §164.308(a)(3)–(5) | 人员安全、信息访问管理、安全意识与培训 | 入转离职账号开通/回收记录（Windows 4722/4726/4738 等，写卡时核对）、培训签到与测验记录 |
| HIPAA §164.308(a)(6)–(7)、(b) | 安全事件处置规程、应急计划（备份、灾难恢复、紧急模式运行）、业务伙伴协议（BAA） | 事件响应预案与演练记录、备份恢复测试记录、有效 BAA 清单与签署日期 |
| HIPAA §164.312(a)–(e) | 访问控制（唯一用户 ID、紧急访问、自动注销、加密解密）、**审计控制 (b)**、完整性控制 (c)、身份认证 (d)、传输安全 (e) | 唯一账号与共享账号例外清单、审计日志开启状态与覆盖范围（对应 `<LOG_PATH>`）、完整性哈希校验、TLS/存储加密配置 |
| HIPAA §164.314 | 组织要求：业务伙伴履约（如 BA 报告安全事件）与集团卫生保健安排（非泄露通报时限条款） | BA 合同义务矩阵、BA 向 Covered Entity 的报告记录 |
| GDPR Art.5 / Art.6 | Art.5 七项原则（合法公平透明、目的限定、数据最小化、准确性、存储期限限制、完整性与保密性、问责）+ Art.5(2) 控制者证明责任；Art.6(1)(a)–(f) 六项合法性基础 | 处理活动记录（ROPA，链接 [数据血缘与 ROPA](../数据资产测绘/数据血缘与ROPA检查卡.md)）、同意记录、合同/法定义务/正当利益评估（LIA） |
| GDPR Art.32 | 处理安全：与风险相适应的技术与组织措施（TOM）、假名化与加密、CIA 与恢复能力、定期测试评估 | 加密配置、密钥管理记录、渗透/基线测试报告、备份恢复测试、漏洞修复记录 |
| GDPR Art.35（关联 Art.36） | 可能对个人权益造成高风险的处理须事先做 DPIA（如自动化决策画像、大规模处理特殊类别数据、大规模系统监控公共区域等，按条文核对）；残余高风险无法缓解时须事先咨询 DPA | DPIA 报告（触发场景、必要性比例性、风险与缓解措施、负责人/ DPO 意见）、变更重评记录 |
| NIS2 Art.21(2)(a)–(j) | 十类措施：风险分析与安全策略、事件处置、业务连续性与危机管理、供应链安全、系统采购/开发/维护安全（含漏洞披露与处置）、安全有效性评估政策、网络卫生与培训、密码与加密、人力资源与访问控制/资产管理、MFA/持续认证与安全通信 | 十类措施逐项证据台账、漏洞扫描与修复 SLA 记录、供应链 SBOM/评估、MFA 覆盖率与策略导出 |
| NIS2 Art.21 / Art.20 | 管理机构审批风险管理措施、监督实施并承担相应责任（成员国转化法核对） | 董事会/管理层批准记录、安全预算与监督会议纪要 |
| DORA Art.5–15 | ICT 风险管理：治理与管理机构责任、ICT 资产识别、保护与恢复、业务连续性政策与灾难恢复计划、检测与响应计划、数字韧性测试与学习演进（各条精确标题按 EUR-Lex 核对；第三方风险在 Art.28–30） | ICT 资产台账、RTO/RPO 测试记录（衔接 [BCP 灾备检查卡](../治理与审计/BCP灾备与演练检查卡.md)）、韧性测试计划与整改闭环 |
| CRA Art.4 / Art.5 / Art.10（按 EUR-Lex 核对精确标题） | 带数字元素产品基本要求与附件 I 衔接（安全默认、减少已知可利用漏洞、访问控制与数据保护、日志与更新能力等）；重要/关键产品分类及附件 I Part II 漏洞处理要求（漏洞识别、记录、修复或缓解、定期测试、协调披露、安全更新分发的支持期）；精确条号与标题写卡时核对 | 产品安全开发流程记录、SBOM、漏洞接收与协调披露邮箱/平台记录、安全更新发布日志、支持期（support period）声明 |
| CRA Art.14 | 制造商对**被主动利用漏洞**与**严重安全事件**向指定 CSIRT 与 ENISA 通报（经单一报告平台，平台规则按 ENISA/实施条例核对） | 漏洞主动利用证据（在野利用时间、受影响产品版本）、通报草稿与回执、纠正/缓解措施发布时间 |

## 中文核对的通报时限矩阵

下表把法规正文要点与库内 AWS 矩阵做中文核对；**“未超过 X”均指法定最晚边界，正常要求仍是“无不合理/不当迟延（without undue delay）”**。

| 法规 / 报告对象 | 触发条件 | 首次时限与起算点 | 后续/最终报告 | 校核 AWS `REGULATORY_CONTEXT` 的结论 |
| --- | --- | --- | --- | --- |
| HIPAA §164.404（个人） | 未受保护 PHI（unsecured PHI，即未按 HHS 安全港标准加密/销毁）泄露，且不能证明低风险例外（风险评估四因素，§164.402/164.414 核对） | **发现（discovery）后无不合理迟延，且不晚于 60 个日历日**；发现日起算按 §164.404(a)(2)（首次知悉或经合理勤勉应知之日，含员工/代理人知悉） | 内容按 §164.404(c)（泄露简述、涉及 PHI 类型、个人保护措施、机构补救与联系方式） | AWS 写 “without unreasonable delay to individuals” 正确，但漏了 **60 个日历日硬上限**及“日历日非工作日”口径 |
| HIPAA §164.406（媒体） | 同一泄露影响单个州或司法辖区 **超过 500 名**居民（`>500`） | 不晚于 60 个日历日（无不合理迟延），通知有影响力媒体（内容要素 §164.406(c)） | — | AWS 提到 “media (if >500 individuals)”，但应精确为“同一州/辖区居民 >500”，而非全国总人数 |
| HIPAA §164.408（HHS） | 影响 >=500 人的泄露 / 影响 <500 人的泄露汇总 | **>=500 人**：同一个人通报节奏，不晚于 60 个日历日；**<500 人**：按日历年汇总，在**日历年结束后 60 日内**提交 | BA 向 Covered Entity 通知按 §164.410（通常不晚于 60 个日历日，BAA 可缩短） | AWS 统一写 “60 days to HHS” **对小规模泄露不准确**；<500 人不是每起 60 天，而是年度汇总时限 |
| GDPR Art.33（监管机构） | 发生个人数据泄露（personal data breach，含可用性破坏如勒索加密导致不可访问，按文本核对），除“不太可能对个人权利和自由产生风险”外均须通报 | **知悉（aware）后无不合理迟延，在可行情况下不晚于 72 小时**；72h 内未提交须附迟延理由（Art.33(1)） | Art.33(4) 允许**分阶段（phased）**提供信息；Art.33(5) 要求记录每一次泄露（含未通报的理由） | AWS 写 72h 与 DPA 正确；补充：**时钟起算 awareness**（有合理程度把握泄露已发生，不需等取证完毕）而非 root cause 确认 |
| GDPR Art.34（数据主体） | 泄露可能对自然人权利和自由造成**高风险（high risk）** | **无不合理迟延**（**没有 72 小时上限**，72h 规则不直接套用于个人通知） | Art.34(3) 三种豁免：加密等使未授权者无法读取、后续措施确保高风险不再可能发生、成本不相称时改为公开通告 | AWS 写 “Without undue delay” 正确；漏列 Art.34(3) 豁免与“高风险判断依据需留档” |
| NIS2 Art.23(4)（CSIRT/主管机关） | 重大事件（significant incident，按 Art.23(3) 影响严重度/范围参数评估；各国转化法可能细化） | **Early warning：知悉后 24 小时内**（说明疑似恶意行为及是否可能造成跨境影响） | **Incident notification：知悉后 72 小时内**（初步严重度/影响评估、IoC 如适用）；**Final report：事件处置完成后 1 个月内**（若持续事件，在 72h 报告后提供进展报告，处置后交 final report） | AWS 写 24h/72h/1 month 基本一致；需补充：持续事件交 progress report 而非等 1 个月、信任服务提供者等特定主体另有时限（Art.23(5) 写卡时核对）、国内转化法补充要求 |
| DORA Art.19–21 及 RTS（金融主管机关） | **重大（major）** ICT 相关事件（按 DORA 报告 RTS 分类阈值：受影响客户数、数据完整性/保密性影响、关键业务线中断时长、经济损失、地理扩散等判定） | 法定文本只写尽快；**RTS 时限（按公开规则整理，文号与小时起算核对 EUR-Lex）**：分类为重大后 **4 小时内**提交 initial notification，且**不晚于检测后 24 小时** | **Intermediate report：72 小时内**（按 RTS 触发节点核对）；**Final report：1 个月内**（起算锚点按 RTS 核对） | AWS 写 “4 hours of classification / 72 hours / 1 month” 只对了主要锚点；**漏了不晚于检测后 24 小时的上限**，且时限来源不在 Art.5–15，应引 Art.17–23 + RTS；另注意 DORA Art.22 重大网络威胁通报是单独义务 |
| CRA Art.14（CSIRT / ENISA） | 制造商知悉产品存在**被主动利用漏洞（actively exploited vulnerability）**，或发生影响产品安全的**严重事件** | 主动利用漏洞：知悉后 **24 小时内** early warning、**72 小时内** vulnerability notification；严重安全事件：知悉后 **24 小时内** early warning、**72 小时内** incident notification | 主动利用漏洞：纠正或缓解措施可用后 **14 天内** final report；严重事件：**1 个月内** final report（具体字段与起算点按 Art.14 与平台规则核对） | AWS 表**完全未列 CRA**；CRA Art.14 通报义务适用日期（公开信息为 2026-09-11）早于全面合规日（2027-12-11），面向欧盟市场软件/固件团队应单独纳入值班手册 |

**CRA 漏洞处置生命周期核对要点**（衔接附件 I Part II 与 Art.13/14 边界，精确条号按 EUR-Lex 核对）：

1. **发现与接收**：公开漏洞接收渠道（安全邮箱/协调披露政策）7×24 监控；记录接收时间 `received_at`、报告者联系方式（脱敏台账编号）、受影响版本。
2. **定级与在野利用判定**：区分“潜在漏洞（potential）”与“已被主动利用（actively exploited）”；一旦判定为被主动利用，CRA Art.14 的 24h 时钟立即起算，不等补丁开发完成。内部可设更严目标（例如 4h 内完成初判）但不得把内部 SLA 当成法定宽限。
3. **修复与缓解**：临时缓解（配置开关、WAF 规则、禁用功能）与正式修复（代码补丁、固件升级）分别记录；提供安全更新并明确支持期（support period）与生命周期结束日期。
4. **披露与复验**：补丁发布后验证安装包签名、回滚方案与受影响存量用户升级触达；Art.14 final report 的 14 天起算锚点是纠正/缓解措施可用时间（按条文核对），保留补丁发布时间证明。
5. **TLPT 衔接（`R-FRM-04`）**：红队威胁主导渗透测试属于 DORA **Art.26–27**（TLPT 与测试人员要求，配合 TIBER-EU 等框架），不属于 Art.5–15，也不是事件通报时限条款；校核时不要把 `R-FRM-04` 产出物挂到通报时限矩阵下。

## 完整命令

1. 离线核对事件台账的各法规通报截止时间（Python 3 标准库，无网络访问；命令 `python <SLA_SCRIPT> <INCIDENT_LEDGER_CSV> <OUTPUT_JSON>`）。规则只用于初筛，法律结论由人工复核：

```python
# sla_check.py：按合成台账计算法规通报截止时间与逾期状态（仅初筛，非法律意见）
import csv, json, sys
from datetime import datetime, timedelta, timezone

def parse_ts(value):
    # 解析 ISO-8601 时间；无时区时拒绝处理，防止把本地时间误当 UTC
    if not value:
        return None
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp missing timezone: " + value)
    return dt.astimezone(timezone.utc)

def add_hours(base, hours):
    return (base + timedelta(hours=hours)).isoformat().replace("+00:00", "Z") if base else None

def deadlines(row):
    # 每行按选定 regime 输出候选规则；多法域同时适用时应对每个法域各生成一条台账记录
    regime = row["regime"].strip().upper()
    aware = parse_ts(row.get("aware_at", ""))
    det = parse_ts(row.get("detected_at", ""))
    cls = parse_ts(row.get("classified_at", ""))
    notified = parse_ts(row.get("notified_at", ""))
    rules = []
    if regime == "GDPR33":
        rules.append(("DPA_initial_72h_from_aware", add_hours(aware, 72)))
    elif regime == "HIPAA_HHS_GE500":
        # 60 个日历日按 24h*60 近似展示；严格日历日规则应以当地午夜零点计算，正式申报前人工复核
        rules.append(("HHS_initial_60d_approx", add_hours(aware or det, 60 * 24)))
    elif regime == "NIS2":
        rules.append(("early_warning_24h", add_hours(aware, 24)))
        rules.append(("incident_notification_72h", add_hours(aware, 72)))
    elif regime == "DORA":
        # RTS 初报：分类后 4h，且不晚于检测后 24h（取较早者）
        c4 = parse_ts(cls and (cls + timedelta(hours=4)).isoformat())
        d24 = parse_ts(det and (det + timedelta(hours=24)).isoformat())
        cand = [x for x in (c4, d24) if x is not None]
        rules.append(("initial_notification", min(cand).isoformat().replace("+00:00", "Z") if cand else None))
        rules.append(("intermediate_72h", add_hours(cls, 72)))
    elif regime == "CRA14_EXPLOITED":
        rules.append(("early_warning_24h", add_hours(aware, 24)))
        rules.append(("vulnerability_notification_72h", add_hours(aware, 72)))
    out = []
    now = datetime(2026, 12, 24, tzinfo=timezone.utc)  # 离线固定评估时点；实际使用时改为 datetime.now(timezone.utc)
    for name, due in rules:
        due_dt = parse_ts(due) if due else None
        overdue = bool(due_dt and (notified > due_dt if notified else now > due_dt))
        out.append({"incident_id": row["incident_id"], "regime": regime, "rule": name,
                    "due_at": due, "notified_at": row.get("notified_at") or None,
                    "overdue_or_unreported": overdue})
    return out

with open(sys.argv[1], encoding="utf-8-sig", newline="") as fh:
    results = []
    for row in csv.DictReader(fh):
        results.extend(deadlines(row))
with open(sys.argv[2], "w", encoding="utf-8") as out:
    json.dump(results, out, ensure_ascii=False, indent=2)
print(json.dumps({"rows": len(results), "flagged": sum(1 for r in results if r["overdue_or_unreported"])}))
```

2. 核对通报回执归档与台账关联（只读 PowerShell）：

```powershell
# 列出回执目录中的 PDF/邮件归档文件哈希，核对每起事件是否有回执文件（仅核对存在性，不打开敏感正文）
Get-ChildItem -Path '<RECEIPT_DIR>' -File -Recurse -Include *.pdf,*.eml,*.json |
  Select-Object FullName, Length, LastWriteTimeUtc, @{n='SHA256';e={(Get-FileHash $_.FullName -Algorithm SHA256).Hash}} |
  ConvertTo-Json -Depth 3
```

## 预期输出或字段样例

合成台账 `<INCIDENT_LEDGER_CSV>` 示例（全为合成值，时区均为 UTC）：

```csv
incident_id,regime,event_type,detected_at,aware_at,classified_at,notified_at,authority
INC-0001,GDPR33,unauthorized_disclosure,2026-12-21T08:00:00Z,2026-12-21T12:00:00Z,2026-12-21T14:00:00Z,2026-12-22T09:00:00Z,DPA-EXAMPLE
INC-0002,DORA,major_ict_outage,2026-12-24T01:00:00Z,2026-12-24T01:30:00Z,2026-12-24T05:00:00Z,,FIN-REG-EXAMPLE
```

脚本标准输出示例：`{"rows": 4, "flagged": 1}`。其中 `INC-0002` 的 DORA initial deadline 取 `min(classified+4h=09:00Z, detected+24h=次日01:00Z)` 即 `2026-12-24T09:00:00Z`；若运行固定评估时点为 `2026-12-24T00:00:00Z` 且未通报则判为未超期，若将脚本内固定时点改为当前真实时间后超过 `09:00Z` 仍未通报则 `overdue_or_unreported=true`。

回执哈希样例字段：`FullName`（`<RECEIPT_DIR>\INC-0001-DPA.pdf`）、`Length`、`LastWriteTimeUtc`、`SHA256`。

## 失败或空结果判据

- **空结果含义**：台账为空只说明“没有登记事件”，不说明未发生泄露或已履行义务；需先核对 SIEM 安全事件、EDR 勒索告警、备份不可用事件是否进入事件台账（SIEM 日志字段 `<LOG_PATH>`、`<EVENT_ID>` 按平台写卡时核对）。
- **缺 `aware_at` / `classified_at`**：脚本输出 `due_at=null`，不能被解释为“无需通报”；应补做时间线还原，以最早具备合理把握确认事件的时间作为保守起算点并记录判断依据。
- **权限不足或文件缺失**：`PermissionError` / 路径不存在时退出码非 0；台账编码非 UTF-8 时中文列名可能读取失败，使用 `utf-8-sig` 保存导出。
- **近似换算误差**：脚本中 HIPAA 60 日历日按 `60*24h` 近似，跨夏令时或法定日历日零点规则可能相差数小时；CRA 14 天同理，正式提交前由人工按日历日规则重算。
- **跨法域重叠**：勒索软件事件可能同时触发 NIS2/DORA（可用性）+ GDPR/HIPAA（数据泄露）+ CRA（若影响产品安全），只跑单一 `regime` 行会漏报；需要同一事件按多个法域分别建行并保留不通报理由（GDPR Art.33(5) 等）。

## 对应事件与日志字段

- 事件台账 `<INCIDENT_LEDGER_CSV>`：`incident_id`、`regime`、`event_type`、`detected_at`、`aware_at`、`classified_at`、`notified_at`、`authority`、`receipt_sha256`、`non_notification_reason`。
- 漏洞处置台账 `<VULN_LEDGER_CSV>`：`vuln_id`、`cve`（合成如 `CVE-2026-00001`）、`product_version`、`received_at`、`actively_exploited_at`、`triage_done_at`、`mitigation_available_at`、`patch_released_at`、`reported_at`、`final_report_due_at`、`tlp`。
- 关联 SIEM/终端/云审计事件（用于支撑 `detected_at` 和泄露范围判断，具体 `<EVENT_ID>` 写卡时核对）：Windows 安全日志 4624/4625（登录）、4663/4660（对象访问/删除，需开启审核）、Sysmon 1/3/11（进程/网络/文件创建，按部署配置）；EDR 勒索/外泄告警 `<EVENT_ID>`（写卡时核对）；云审计日志（CloudTrail `eventName`/`eventTime`/`sourceIPAddress` 或等价字段）。所有日志路径用 `<LOG_PATH>` 占位，不记录真实 PHI 或个人信息正文。

## 来源与许可

| 来源 | 地址与版本 | 许可与适用条件 |
| --- | --- | --- |
| HIPAA Security Rule / Breach Notification Rule（eCFR 45 CFR Part 164 Subparts C、D；HHS Breach Notification） | <https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164>；<https://www.hhs.gov/hipaa/for-professionals/breach-notification/index.html>；取得 2026-12-24 | 美国联邦政府法规与公开说明属公有领域（第三方材料除外）；正式适用以现行文本为准 |
| GDPR（Regulation (EU) 2016/679） | <https://eur-lex.europa.eu/eli/reg/2016/679/oj>；Art.5/6/32/33/34/35；取得 2026-12-24 | 欧盟法律文本 © 欧盟委员会（EUR-Lex 法律文本重用政策，非版权限制或注明来源）；以现行合并文本核对 |
| NIS2（Directive (EU) 2022/2555）与实施条例 | <https://eur-lex.europa.eu/eli/dir/2022/2555/oj>；Art.21/23；实施条例 (EU) 2024/2690（编号写卡时核对）；取得 2026-12-24 | 同上；另须核对各成员国转化法 |
| DORA（Regulation (EU) 2022/2554）及报告 RTS | <https://eur-lex.europa.eu/eli/reg/2022/2554/oj>；Art.5–15、17–23、26–27 与补充授权条例（RTS 具体文号写卡时在 EUR-Lex 检索 Regulation 2022/2554 补充立法核对）；取得 2026-12-24 | 同上；RTS 文号与小时起算锚点以 EUR-Lex 原文为准 |
| CRA（Regulation (EU) 2024/2847） | <https://eur-lex.europa.eu/eli/reg/2024/2847/oj>；Art.4/5/10/13/14 与附件 I、Art.71 适用日期；取得 2026-12-24 | 同上；适用阶段以 EUR-Lex 现行文本核对 |
| 库内 AWS 事件响应预案 `REGULATORY_CONTEXT.md` | [库内原文](../../检测响应/云事件响应/AWS事件响应预案与Athena查询-aws-samples/原文/REGULATORY_CONTEXT.md)，上游 `aws-samples/aws-incident-response-playbooks` 提交 `6e2341d988cf696cf203b34cc1711e06ed127b51`（见库内文件清单）；取得 2026-12-24 | 原仓库许可按上游归档（MIT-0 类许可写卡时核对）；本卡仅作静态摘录校核，其内容本身声明非法律意见 |
| 本卡中文矩阵与 Python 脚本 | 项目自写，2026-12-24 | MIT；仅用于合规工程初筛 |

证据状态：静态摘录（仅核对公开规范/法规框架与库内静态原文；未在真实监管申报系统或靶场运行通报流程）。
