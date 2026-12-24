# ISO 与 NIST 控制映射检查卡

适用系统与版本：ISO/IEC 27001:2022 Annex A、ISO/IEC 27701:2019、ISO/IEC 27017:2015、ISO/IEC 27018:2019；NIST Cybersecurity Framework (CSF) 2.0（2024-02-26）与 NIST SP 800-53 Rev.5；映射到本库检查卡与 Prowler 合规框架定义（Prowler 版本按部署/安装版本核对，框架定义位于其 `compliance/` 目录） ｜ 权限与前提：只读查阅标准结构索引、本库卡片、Prowler 框架 JSON 定义与评估结果导出；不执行云扫描（Prowler 实跑需单独授权与只读凭据）、不修改合规配置、不导出真实云资源明细或凭据 ｜ 完整命令：见 `## 完整命令`（Prowler 版本与合规定义只读解析、`jq` 框架/要求映射、离线 Python 交叉映射覆盖检查、合成映射 JSON 与报告字段样例） ｜ 预期输出或字段样例：框架名称/版本/要求数/检查数、控制族到本库卡片映射数、缺口控制项、Prowler 结果字段（`CheckID`/`Status`/`Severity`/`ResourceId`/`Region`/`Compliance`）；合成 JSON 样例 ｜ 失败或空结果判据：Prowler 未安装/定义目录路径变化/框架 JSON 字段结构随版本变化需核对；框架定义缺失不代表控制项不存在；`Requirements` 中 `Checks` 为空表示该要求无自动检查，需人工证据；映射表覆盖不等于认证/审计通过；标准版本漂移（27001:2013→2022、CSF 1.1→2.0、800-53 Rev.4→5）会导致旧对照失效；空扫描结果可能是权限不足/区域未选 ｜ 对应事件与日志字段：Prowler 评估输出 `<PROWLER_OUTPUT_JSON>`（`CheckID`、`CheckTitle`、`Status`、`StatusExtended`、`Severity`、`ServiceName`、`ResourceId`、`ResourceArn`、`AccountId`、`Region`、`Compliance`、`Risk`）；框架定义 JSON `<PROWLER_COMPLIANCE_JSON>`（`Framework`、`Provider`、`Version`、`Requirements[].Id`、`Description`、`Checks[]`）；映射台账 `<CROSSWALK_JSONL>`（`framework`、`version`、`control_id`、`card_path`、`evidence_type`、`owner`、`status`、`last_reviewed`）；云审计事件字段见各卡 ｜ 来源与许可：ISO/IEC 标准公开摘要与结构索引（标准正文需购买/授权获取，不随库归档）、NIST CSF 2.0 与 SP 800-53 Rev.5 公开出版物（NIST，公共领域/按 NIST 条款）、Prowler 开源项目文档与仓库（Apache-2.0）；自写脚本与映射 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-138`，把 ISO/IEC 27001:2022、27701:2019、27017/27018、NIST CSF 2.0 与 SP 800-53 Rev.5 映射到本库既有检查卡，并复用 Prowler 框架定义文本/检查清单。**ISO 标准正文未随库归档**，控制项编号、标题与子项以正式标准文本核对；NIST 出版物以官方公开版本核对；本卡不构成认证/审计意见。

## 适用系统与版本

- **ISO/IEC 27001:2022 Annex A（93 项控制，4 个主题）**：
  - **A.5 组织控制（Organizational controls，37 项）**：如 A.5.1 信息安全策略、A.5.7 威胁情报、A.5.10 信息/资产可接受使用、A.5.12 信息分类、A.5.15 访问控制、A.5.17 鉴别信息、A.5.18 访问权、A.5.23 云服务使用信息安全、A.5.24 信息安全事件管理与改进、A.5.29 中断期间信息安全、A.5.30 ICT 就绪、A.5.34 隐私与 PII 保护、A.5.36 符合政策/规则/标准。
  - **A.6 人员控制（People controls，8 项）**：如 A.6.1 筛选、A.6.3 意识与培训、A.6.4 纪律过程、A.6.5 终止或变更职责、A.6.7 远程工作、A.6.8 信息安全事件报告。
  - **A.7 物理控制（Physical controls，14 项）**：如 A.7.1 物理安全边界、A.7.2 物理进入、A.7.4 物理安全监控、A.7.5 物理与环境保护、A.7.10 存储介质、A.7.13 设备维护、A.7.14 设备安全退役或再利用。
  - **A.8 技术控制（Technological controls，34 项）**：如 A.8.2 特权访问权、A.8.3 信息访问限制、A.8.5 安全鉴别、A.8.7 恶意软件防范、A.8.8 技术脆弱性管理、A.8.9 配置管理、A.8.12 数据防泄漏、A.8.15 日志、A.8.16 监视活动、A.8.17 时钟同步、A.8.20 网络、A.8.23 Web 过滤、A.8.24 密码技术使用、A.8.25 安全开发生命周期、A.8.28 安全编码、A.8.32 变更管理。
  - 说明：ISO 27001:2013 的旧控制编号（如 A.12.4 日志与监视、A.9 访问控制）与 2022 版不一一对应，旧对照表需按 2022 版迁移核对。
- **ISO/IEC 27701:2019（隐私信息管理扩展，基于 27001/27002:2013 与 27701 自身）**：面向 PII 控制者与处理者，要求与指引包括：PII 处理目的与合法性基础、同意获取、隐私设计与默认隐私、与处理者/共同控制者合同、处理活动记录、PII 主体权利响应、PII 泄露通知、隐私影响评估（PIA）、跨境传输、终止后返还/删除、处理者指令与协助义务等；附录包含 PII 控制者（Annex A）与 PII 处理者（Annex B）控制以及映射到 27002 的指引。**具体条款编号（如 5/6/7/8 章、A.7.x/B.8.x）以标准文本核对**；若需采用 27701 新版本（如 ISO/IEC 27701:2025 如果发布/适用）按现行版核对差异。
- **ISO/IEC 27017:2015 与 ISO/IEC 27018:2019**：
  - 27017：ISO/IEC 27002 的云服务扩展，补充云服务客户与云服务提供商角色责任（共享责任、云资产归属、客户数据删除/返还、虚拟环境隔离、云管理界面安全、监控与日志责任等）。
  - 27018：公有云作为 PII 处理者时的 PII 保护扩展（同意/指令、PII 披露与通知、PII 主体权利协助、PII 返还/删除/处置、跨境与分包处理者、审计与合规证据等）。
  - 控制标识（如 CLD.* 扩展）以标准文本核对；本卡仅给出主题映射。
- **NIST CSF 2.0（2024-02-26，6 个功能/Function，22 个类别/Category，106 个子类别/Subcategory 参考官方文档核对）**：
  - **GOVERN（GV）**：GV.OC 组织背景、GV.RM 风险管理策略、GV.RR 角色/职责/权限、GV.PO 政策、GV.OV 监督、GV.SC 网络安全供应链风险管理。
  - **IDENTIFY（ID）**：ID.AM 资产管理、ID.RA 风险评估、ID.IM 改进。
  - **PROTECT（PR）**：PR.AA 身份管理与访问控制、PR.AT 意识与培训、PR.DS 数据安全、PR.PS 平台安全、PR.IR 技术基础设施韧性。
  - **DETECT（DE）**：DE.CM 持续监视、DE.AE 不良事件分析。
  - **RESPOND（RS）**：RS.MA 事件管理、RS.AN 事件分析、RS.CO 报告与沟通、RS.MI 事件缓解。
  - **RECOVER（RC）**：RC.RP 事件恢复计划执行、RC.CO 恢复沟通。
- **NIST SP 800-53 Rev.5（2020-09，20 个控制族，1000+ 控制/增强项概略）**：AC 访问控制、AT 意识与培训、AU 审计与问责、CA 评估/授权/监视、CM 配置管理、CP 应急计划、IA 身份鉴别与认证、IR 事件响应、MA 维护、MP 介质保护、PE 物理与环境保护、PL 规划、PM 项目管理、PS 人员安全、PT PII 处理与透明度、RA 风险评估、SA 系统与服务采购、SC 系统与通信保护、SI 系统与信息完整性、SR 供应链风险管理。具体控制编号/参数/增强项以 NIST 出版物与 OSCAL 目录核对。

## 权限与前提

- 只读访问本库卡片、Prowler 合规框架 JSON 定义、Prowler 输出 JSON（脱敏导出，不含凭据/敏感资源值）、交叉映射台账 `<CROSSWALK_JSONL>`；不执行 Prowler 云上实际扫描（如需运行需单独授权与只读凭据、指定账号/区域/检查项，且输出脱敏）。
- 只读查看 Prowler 安装路径中的 `compliance/<provider>/*.json` 与相关检查元数据；不修改框架定义或本机环境。
- 占位符：`<PROWLER_INSTALL_DIR>`、`<PROWLER_COMPLIANCE_JSON>`、`<PROWLER_OUTPUT_JSON>`、`<CROSSWALK_JSONL>`、`<OUTPUT_JSON>`、`<FW_NAME>`、`<FW_VERSION>`、`<ACCOUNT_ID>`、`<REGION>`、`<CHECK_ID>`、`<CARD_PATH>`、`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>`、`<USER>`。

## 完整命令

1. Prowler 安装与合规定义只读查看（命令名/参数以安装版本 `--help` 核对；不执行云扫描）：

```bash
# 查看版本与安装位置（如果未安装，仅记录缺口，不影响交叉映射表使用）
python3 -m pip show prowler 2>/dev/null | sed -n '1,10p'
python3 -c "import prowler, os; print(os.path.dirname(prowler.__file__))" 2>/dev/null

# 查找合规定义目录与文件（以实际安装目录替换 <PROWLER_INSTALL_DIR>）
find <PROWLER_INSTALL_DIR> -maxdepth 4 -type d -iname '*compliance*' 2>/dev/null | head -n 20
find <PROWLER_INSTALL_DIR> -maxdepth 5 -type f -name '*.json' 2>/dev/null | grep -i compliance | head -n 40

# 列出某个框架定义文件的顶层字段与要求数量（字段名以实际版本 JSON 核对）
jq '{Framework, Provider, Version, Description, requirements_count: ((.Requirements // .requirements // []) | length)}' <PROWLER_COMPLIANCE_JSON>

# 展开要求与检查列表（示例：前 20 条 requirement id 与关联 check 数量）
jq -r '(.Requirements // .requirements // [])[:20][] |
       [(.Id // .id // "<NO_ID>"), ((.Checks // .checks // []) | length | tostring)] | @tsv' <PROWLER_COMPLIANCE_JSON>
```

2. 离线交叉映射与覆盖检查脚本。保存为 `<CROSSWALK_CHECK>`，命令 `python <CROSSWALK_CHECK> <CROSSWALK_JSONL> <PROWLER_COMPLIANCE_JSON> <OUTPUT_JSON>`（可选第三/第四参数扩展；输入映射台账每行一个控制项）：

```bash
python3 - <CROSSWALK_JSONL> <PROWLER_COMPLIANCE_JSON> <OUTPUT_JSON> <<'PY'
# iso_nist_crosswalk_check.py：检查框架→本库卡片的映射覆盖、缺口与 Prowler 检查关联
import json, sys
from collections import Counter, defaultdict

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

def main(crosswalk_path, prowler_path, out_path):
    rows, bad = load_jsonl(crosswalk_path)
    try:
        with open(prowler_path, encoding="utf-8", errors="replace") as fh:
            prowler = json.load(fh)
    except Exception:
        prowler = {}
    reqs = prowler.get("Requirements", prowler.get("requirements", [])) or []
    prowler_checks_by_req = {}
    for r in reqs:
        if isinstance(r, dict):
            rid = str(r.get("Id", r.get("id", "")))
            prowler_checks_by_req[rid] = r.get("Checks", r.get("checks", [])) or []
    framework = str(prowler.get("Framework", prowler.get("framework", "<UNKNOWN>")))
    version = str(prowler.get("Version", prowler.get("version", "")))
    provider = str(prowler.get("Provider", prowler.get("provider", "")))

    # 统计每个框架/版本的控制覆盖；同一控制项允许多张卡（如治理+技术）
    by_fw = defaultdict(lambda: {"controls": set(), "cards": Counter(), "missing_evidence": [], "stale": []})
    status_counts = Counter()
    for r in rows:
        fw = str(r.get("framework", "<UNKNOWN>"))
        fw_key = f"{fw}:{r.get('version', '')}"
        cid = str(r.get("control_id", ""))
        by_fw[fw_key]["controls"].add(cid)
        card = str(r.get("card_path", ""))
        if card:
            by_fw[fw_key]["cards"][card] += 1
        if not str(r.get("evidence_type", "")).strip():
            by_fw[fw_key]["missing_evidence"].append(cid)
        if str(r.get("status", "mapped")).lower() in ("unmapped", "gap", "open", "todo"):
            by_fw[fw_key]["missing_evidence"].append(cid)
        if not str(r.get("last_reviewed", "")).startswith("2026"):
            by_fw[fw_key]["stale"].append({"control_id": cid, "last_reviewed": r.get("last_reviewed", "")})
        status_counts[str(r.get("status", "mapped")).lower()] += 1

    # 若提供了 Prowler 框架要求，检查每个要求是否至少被一条映射引用（按控制项前缀匹配）
    prowler_unmapped = []
    mapped_controls = {str(r.get("control_id", "")) for r in rows}
    for r in reqs:
        if not isinstance(r, dict):
            continue
        rid = str(r.get("Id", r.get("id", "")))
        if not any(c == rid or c.startswith(rid + ".") or c.startswith(rid + "-") for c in mapped_controls):
            prowler_unmapped.append({"requirement": rid, "checks": len(prowler_checks_by_req.get(rid, []))})

    result = {
        "crosswalk": {
            "rows": len(rows), "malformed_lines": bad, "status_counts": dict(status_counts),
            "frameworks": {
                k: {"controls": len(v["controls"]),
                    "cards_used": dict(v["cards"].most_common(20)),
                    "missing_evidence_or_unmapped": v["missing_evidence"][:20],
                    "stale_review_examples": v["stale"][:20]}
                for k, v in sorted(by_fw.items())
            },
        },
        "prowler": {
            "framework": framework, "provider": provider, "version": version,
            "requirements": len(reqs),
            "requirements_without_check": sum(1 for v in prowler_checks_by_req.values() if not v),
            "requirements_not_in_crosswalk": prowler_unmapped[:30],
        },
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: python iso_nist_crosswalk_check.py <CROSSWALK_JSONL> <PROWLER_COMPLIANCE_JSON> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2], sys.argv[3])
PY
```

参数就地说明：不同 Prowler 版本的框架 JSON 可能使用 `Requirements`/`requirements`、`Checks`/`checks`，脚本做了兼容但字段语义仍需按实际版本核对；控制项 ID 匹配按前缀近似（如 `A.8.15` 与 `A.8.15.1`），Prowler 要求 ID 可能为 `ISO27001:2022_A.8.15` 等前缀形式，脚本只做覆盖提示；`last_reviewed` 以 `"2026"` 判断是否当年复核仅为示例阈值，实际按制度设复核周期。

3. 使用 Prowler 输出 JSON 汇总（只读取已导出的脱敏结果，字段名按版本核对）：

```bash
# 按框架要求/状态统计（Prowler 输出字段：CheckID/Status/Severity/ResourceArn/Region/Compliance 等，写卡时核对）
jq -r '.[] | [(.Status // "<NONE>"), (.Severity // "<NONE>")] | @tsv' <PROWLER_OUTPUT_JSON> 2>/dev/null | sort | uniq -c | sort -nr
# 筛选 FAIL 且关联到目标框架的检查（不输出完整 ARN/账号，打印脱敏字段占位）
jq -c '.[] | select(.Status == "FAIL") | {CheckID, Severity, ServiceName, Region, AccountId, StatusExtended,
        Compliance: ((.Compliance // []) | map(select(.Framework // "" | test("<FW_NAME>";"i"))))}' <PROWLER_OUTPUT_JSON> 2>/dev/null | head -n 40
```

`Prowler` 实际扫描命令（如 `prowler aws --compliance <FW_NAME> ...`）仅作参考，**需另行获得授权与只读凭据，本卡不执行**；命令名与参数以 `<PROWLER_INSTALL_DIR>` 对应版本 `--help` 核对。

## 控制映射索引（自写，条款/控制编号以官方文本核对）

### ISO/IEC 27001:2022 Annex A → 本库卡片

| ISO 27001:2022 控制示例 | 主题 | 本库检查卡/材料 | 证据类型与备注 |
| --- | --- | --- | --- |
| A.5.7 威胁情报 | 威胁情报收集与分析 | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)、[TEE 远程证明与审计](../隐私计算/TEE远程证明与审计.md)（日志/告警） | 威胁情报订阅/告警工单记录；本库暂无独立威胁情报卡 |
| A.5.12 信息分类 / A.5.13 信息标记 | 数据分类分级 | [分类分级规则与标签](../数据分类分级/分类分级规则与标签.md)、[分类分级规则与标签（目录）](../数据分类分级/README.md) | 分类分级台账与标签配置 |
| A.5.15 访问控制 / A.8.2 特权访问 / A.8.5 安全鉴别 | 身份与访问管理 | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)（身份鉴别/访问控制自查）、[Vault 机制与审计事件](../Secrets与日志脱敏/Vault机制与审计事件.md)（AppRole/K8s 认证、策略） | 权限矩阵、MFA、审计日志 |
| A.5.23 云服务使用信息安全 | 云服务安全 | [云原生 Secret 轮换与审计](../Secrets与日志脱敏/云原生Secret轮换与审计.md)、[云 DLP 与对象存储审计](../DLP与数据外发/云DLP与对象存储审计.md) | 云配置/审计事件与责任矩阵 |
| A.5.34 隐私与 PII 保护 | 隐私工程 | [PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md)、[GDPR 第五章与 SCC 映射](../数据出境/GDPR第五章与SCC映射.md) | PBOM、PIA/DPIA、跨境依据 |
| A.8.7 恶意软件防范 | 恶意代码防护 | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)（恶意代码防范项）、[TEE 远程证明与审计](../隐私计算/TEE远程证明与审计.md)（可信启动对照） | EDR 策略/日志；本库缺独立 EDR 检测卡（缺口） |
| A.8.8 技术脆弱性管理 | 漏洞/基线管理 | [等保 2.0 与密评检查项](等保2.0与密评检查项.md)、[OpenSCAP 合规扫描与基准评估](../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/README.md) | XCCDF/OVAL 结果与修复记录 |
| A.8.12 数据防泄漏 | DLP | [端点 DLP 策略与事件](../DLP与数据外发/端点DLP策略与事件.md)、[网络出口 DLP 检测映射](../DLP与数据外发/网络出口DLP检测映射.md)、[云 DLP 与对象存储审计](../DLP与数据外发/云DLP与对象存储审计.md) | DLP 策略、事件与告警处置 |
| A.8.15 日志 / A.8.16 监视 / A.8.17 时钟同步 | 日志与监视 | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)、[日志脱敏字段与规则](../Secrets与日志脱敏/日志脱敏字段与规则.md) | 留存跨度、字段完整性、时钟同步 |
| A.8.24 密码技术使用 | 加密与密钥管理 | [令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)、[Vault 机制与审计事件](../Secrets与日志脱敏/Vault机制与审计事件.md)、[FHE 参数与密钥基线](../隐私计算/FHE参数与密钥基线.md)、[TEE 远程证明与审计](../隐私计算/TEE远程证明与审计.md) | 算法/密钥配置与审计 |
| A.8.28 安全编码 / A.8.32 变更管理 | 安全开发与变更 | [安全开发/应用安全工程](../../安全开发/应用安全工程/README.md)（按需链接具体卡片）、[PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md) | 代码审查、SAST/依赖扫描与变更记录；本卡只做索引 |

### ISO 27701/27017/27018、NIST CSF 2.0、SP 800-53 Rev.5 → 本库卡片

| 框架/主题示例 | 本库卡片/材料 | 说明 |
| --- | --- | --- |
| ISO 27701 目的/合法性/同意/隐私设计/PIA/处理者合同与删除 | [PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md)、[网安法与个保法审计](../检查卡/网安法与个保法审计.md)、[标准合同与影响评估检查卡](../数据出境/标准合同与影响评估检查卡.md) | 条款编号以 27701 文本核对；与 GDPR/个保法映射互补 |
| ISO 27701 跨境传输与 PII 主体权利 | [GDPR 第五章与 SCC 映射](../数据出境/GDPR第五章与SCC映射.md)、[中国出境制度条款与核对表](../数据出境/中国出境制度条款与核对表.md)、[数据血缘与 ROPA 检查卡](../数据资产测绘/数据血缘与ROPA检查卡.md) | 评估/合同/认证依据与权利响应记录 |
| ISO 27017 共享责任/云监控/客户数据删除 | [云原生 Secret 轮换与审计](../Secrets与日志脱敏/云原生Secret轮换与审计.md)、[云 DLP 与对象存储审计](../DLP与数据外发/云DLP与对象存储审计.md) | 云上责任矩阵与配置证据 |
| ISO 27018 公有云 PII 处理者义务 | [PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md)、[GDPR 第五章与 SCC 映射](../数据出境/GDPR第五章与SCC映射.md)、[日志脱敏字段与规则](../Secrets与日志脱敏/日志脱敏字段与规则.md) | 与云服务协议、DPA、审计权核对 |
| CSF 2.0 GV（治理、风险策略、角色、政策、监督、供应链） | [ISO 与 NIST 控制映射](ISO与NIST控制映射.md)（本卡）、[国内法规条款映射](国内法规条款映射.md)、[PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md) | 治理证据以制度/授权/评审为主，不全是技术日志 |
| CSF 2.0 ID（资产、风险评估、改进） | [数据分类分级规则与标签](../数据分类分级/分类分级规则与标签.md)、[DSPM 发现机制与检测映射](../数据资产测绘/DSPM发现机制与检测映射.md)、[等保 2.0 与密评检查项](等保2.0与密评检查项.md) | 资产盘点、风险登记与整改复测 |
| CSF 2.0 PR（AA/AT/DS/PS/IR） | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)、[Vault 机制与审计事件](../Secrets与日志脱敏/Vault机制与审计事件.md)、[令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)、[等保 2.0 与密评检查项](等保2.0与密评检查项.md) | 访问控制、数据安全、平台安全、韧性配置与审计 |
| CSF 2.0 DE（持续监视、事件分析） | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)、[日志脱敏字段与规则](../Secrets与日志脱敏/日志脱敏字段与规则.md)、[网络出口 DLP 检测映射](../DLP与数据外发/网络出口DLP检测映射.md) | 日志采集/留存、检测规则与告警分析 |
| CSF 2.0 RS/RC（事件管理、分析、沟通、缓解、恢复、沟通） | [网安法与个保法审计](../检查卡/网安法与个保法审计.md)（泄露通知/DPIA）、[等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)（备份恢复/事件证据） | 事件响应与恢复演练记录；本库缺独立 IR 演练卡（可后续补） |
| SP 800-53 AC-2/AC-6 | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)、[Vault 机制与审计事件](../Secrets与日志脱敏/Vault机制与审计事件.md) | 账号管理与最小权限，审计日志 |
| SP 800-53 AU-2/AU-6/AU-12 | [等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)、[日志脱敏字段与规则](../Secrets与日志脱敏/日志脱敏字段与规则.md)、[OpenSCAP 检测映射](../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/检测映射.md) | 审计事件、审查/分析与报告、跨源关联 |
| SP 800-53 SC-7/SC-8/SC-12/SC-13/SC-28 | [令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)、[Vault 机制与审计事件](../Secrets与日志脱敏/Vault机制与审计事件.md)、[TEE 远程证明与审计](../隐私计算/TEE远程证明与审计.md)、[FHE 参数与密钥基线](../隐私计算/FHE参数与密钥基线.md) | 边界保护、传输/存储加密、密钥管理（技术配置证据） |
| SP 800-53 IR-4/IR-6、CP-9/CP-10 | [网安法与个保法审计](../检查卡/网安法与个保法审计.md)、[等保 2.0 日志审计](../检查卡/等保2.0日志审计.md) | 事件处理/报告、备份与恢复；本库缺专门 IR/BCP 卡（缺口） |
| SP 800-53 PT-1/PT-2/PT-5、RA-5、SI-2/SI-4 | [PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md)、[等保 2.0 与密评检查项](等保2.0与密评检查项.md)、[GDPR 第五章与 SCC 映射](../数据出境/GDPR第五章与SCC映射.md) | PII 处理/透明度、漏洞扫描、缺陷修复与系统监控 |
| 云厂商合规映射（Prowler 定义） | 各云配置/日志检查卡（如 [云 DLP 与对象存储审计](../DLP与数据外发/云DLP与对象存储审计.md)） | Prowler 框架/检查仅覆盖其支持的云与检查项，非全量控制 |

> 表中部分卡片名称为概括链接（如 IR/BCP/EDR 独立卡）在本库尚未单列，属于映射缺口而非已覆盖；正式映射前应核对链接存在并按实际卡片补齐。

## 预期输出或字段样例

交叉映射台账单行样例（占位）：

```json
{"framework":"ISO/IEC 27001","version":"2022","control_id":"A.8.15","card_path":"知识库/安全治理与合规/检查卡/等保2.0日志审计.md","evidence_type":"config+log","owner":"<OWNER>","status":"mapped","last_reviewed":"2026-12-10","notes":"日志留存/审计开关证据"}
```

离线检查脚本合成输出：

```json
{
  "crosswalk": {
    "rows": 31,
    "malformed_lines": 0,
    "status_counts": {"mapped": 29, "gap": 2},
    "frameworks": {
      "ISO/IEC 27001:2022": {"controls": 24, "cards_used": {"知识库/安全治理与合规/检查卡/等保2.0日志审计.md": 6}, "missing_evidence_or_unmapped": ["A.8.16"], "stale_review_examples": []},
      "NIST CSF:2.0": {"controls": 7, "cards_used": {"知识库/安全治理与合规/隐私工程/PBOM与隐私设计检查卡.md": 2}, "missing_evidence_or_unmapped": ["GV.RR"], "stale_review_examples": [{"control_id": "RS.CO", "last_reviewed": "2025-11-01"}]}
    }
  },
  "prowler": {
    "framework": "ISO27001",
    "provider": "AWS",
    "version": "2022",
    "requirements": 93,
    "requirements_without_check": 41,
    "requirements_not_in_crosswalk": [{"requirement": "A.8.16", "checks": 0}]
  }
}
```

判读：`requirements_without_check` 说明 Prowler 对该框架中约 41 条要求没有自动检查（需人工证据/制度文档）；`requirements_not_in_crosswalk` 表示本库映射尚未覆盖该要求，是待补缺口。`status_counts.gap` 与 `missing_evidence_or_unmapped` 应转入整改台账；`pass`/`mapped` 都不能直接作为认证或审计通过的证据。

## 失败或空结果判据

- **Prowler 未安装/未找到合规 JSON**：可能是未安装、安装在虚拟环境、目录名随版本调整（`prowler/compliance/<provider>/`）、或只装 CLI 未装数据文件。记录为工具缺口；仍可用本卡映射表与人工证据，不应把「未找到」当作无框架要求。
- **框架 JSON 字段不匹配**：Prowler 不同版本可能使用不同的键名/结构（`Framework`/`framework`、`Requirements`/`requirements`、`Checks`/`checks` 或不同嵌套）；脚本做了有限兼容但需按安装版本核对 schema。解析结果为空可能是字段名变化或文件不是合规定义（如检查元数据 JSON，两者混淆）。
- **`requirements_without_check`**：`Checks` 为空或全部未匹配，说明这些控制项无法由 Prowler 自动评估（组织/人员/物理/治理条款常见），需使用制度、访谈、工单、参会记录等人工证据，不能将它视为「已通过」或「不适用」。
- **版本漂移**：ISO 27001:2013 与 2022 控制编号不直接对应；ISO 27701 可能存在版本更新；CSF 1.1 与 2.0 功能/类别变化明显（2.0 新增 GOVERN）；SP 800-53 Rev.4 与 Rev.5 控制族/编号有调整；Prowler 的框架版本（如 ISO27001:2013 vs 2022、SOC2、PCI 版本）可能滞后于标准更新。所有映射必须记录 `framework` + `version` 并在标准更新时复核。
- **云检查范围缺口**：Prowler 检查覆盖特定云/区域/服务，未涵盖本地数据中心、第三方 SaaS、日志留存年限、组织制度等；云上 `PASS` 不代表等保/ISO 全部条款满足。未授权的云账号/区域不会被扫描，空结果可能是权限不足、区域未选择或检查项过滤，不能判定无风险。
- **映射表与证据脱节**：`mapped` 状态只表示「有对应卡片」，卡片中的检查是否对当前系统有效、证据是否在有效期内（`last_reviewed`）需逐项复核；链接失效/卡片为占位内容属于未完成映射。
- **权限与输出脱敏**：Prowler 输出可能含资源 ARN、账号 ID、区域、配置值（可能涉敏感信息）；导出给本卡前需脱敏/限制访问。读取安装目录权限不足时记录未核实，不使用更高权限绕过。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| Prowler 框架定义 `<PROWLER_COMPLIANCE_JSON>` | `Framework`、`Provider`、`Version`、`Description`、`Requirements[].Id`、`Description`、`Checks[]`（字段名按版本核对） | 复用框架要求与检查映射，识别无自动检查的控制项 | 不把上游描述整段复制到正式映射而忽略版本；记录来源与版本/取得时间 |
| Prowler 评估输出 `<PROWLER_OUTPUT_JSON>` | `CheckID`、`CheckTitle`、`Status`（PASS/FAIL/MANUAL/INFO 等）、`StatusExtended`、`Severity`、`ServiceName`、`ResourceId`、`ResourceArn`（脱敏）、`AccountId`（脱敏）、`Region`、`Compliance`、`Risk` | 自动检查结果与框架合规关联、整改跟踪 | 输出含云账号/资源标识与配置细节，限制访问并脱敏；不保存凭据；扫描需授权与只读凭据 |
| 交叉映射台账 `<CROSSWALK_JSONL>` | `framework`、`version`、`control_id`、`control_title`、`card_path`、`evidence_type`、`owner`、`status`、`last_reviewed`、`notes` | 控制项→检查卡/证据的索引与覆盖度 | 不用 JSON 跟踪替代正文；每条映射可回查卡片与证据，版本变化时更新 |
| 各映射卡片的事件/日志字段 | 日志留存/审计事件（4624/4688/1102/104、auditd、journald）、云配置/审计（Config/CloudTrail）、KMS/密钥审计、DLP/EDR 告警、PBOM/隐私评审记录（各卡详见专门字段表） | 证明控制项落地运行而非仅文档声明 | 每个框架控制项应从卡片获得具体字段；仅有文档无运行日志的控制需在缺口表标注 |
| 证据与评审记录 | 证据编号、文件哈希、采集时间、复核人、例外/风险接受审批、整改工单 | 认证/审计可追溯性 | 证据目录受控；敏感信息脱敏；保留期限按框架与法律要求 |

规则方向（静态摘录级，未实测）：(1) 映射台账中 `status=mapped` 但 `card_path` 不存在/`evidence_type` 为空，或 `last_reviewed` 超过制度周期；(2) Prowler/云评估出现框架要求的 `FAIL` 且未转整改工单，或框架版本更新后未复核映射；(3) 高严重度控制（如 A.8.15 日志、A.8.12 DLP、SC-28 加密）的自动检查从 PASS 变为 FAIL/MANUAL 或配置漂移；(4) 敏感日志/证据导出到未授权位置。误报来源：框架定义版本差异、检查项更名、合法风险接受/例外、云资源变更窗口。

## 来源与许可

- ISO/IEC 标准：ISO/IEC 27001:2022（Information security management systems — Requirements, Annex A）、ISO/IEC 27701:2019（隐私信息管理扩展）、ISO/IEC 27017:2015（云服务安全控制）、ISO/IEC 27018:2019（公有云 PII 处理者保护）。标准正文需经 ISO/IEC 或国家标准机构授权获取，**本库未归档正文**；控制项编号、标题与要求以正式标准文本核对（ISO 官网 <https://www.iso.org/>）。
- NIST：NIST Cybersecurity Framework (CSF) 2.0（NIST CSWP 29，2024-02-26，<https://www.nist.gov/cyberframework>）；NIST SP 800-53 Rev.5（Security and Privacy Controls for Information Systems and Organizations，2020-09，<https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final>）；NIST 出版物为美国政府公开作品，按 NIST 站点条款使用；控制编号/基线以官方 OSCAL/出版物核对。
- Prowler：开源云安全评估工具，文档 <https://docs.prowler.com/>、仓库 <https://github.com/prowler-cloud/prowler>（Apache-2.0）；合规框架定义 JSON 位于其仓库/安装包的 `prowler/compliance/` 下，框架名称、要求与检查映射以所用版本为准；本卡仅引用结构与字段，不复制全套框架定义。
- 库内关联：[等保 2.0 与密评检查项](等保2.0与密评检查项.md)、[国内法规条款映射](国内法规条款映射.md)、[SOC 2 与 PCI DSS 4 证据清单](SOC2与PCIDSS4证据清单.md)、[等保 2.0 日志审计](../检查卡/等保2.0日志审计.md)、[PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md)、[OpenSCAP 合规扫描与基准评估](../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/README.md)。
- 版本与取得时间：2026-12-24；未获取 ISO 标准正文、未运行 Prowler 云扫描、未取得真实评估结果；Prowler 字段与合规文件结构以安装版本核对，ISO/NIST 条款以官方正式文本核对。
- 许可：本卡自写正文、映射表与 Python 脚本采用 MIT；ISO 标准版权归 ISO/IEC 及国家成员体，NIST 公开出版物按 NIST 条款使用，Prowler 按 Apache-2.0；本卡未复制标准或 Prowler 定义原文大段内容。适用条件：授权范围内控制映射、证据索引与检测规则设计，不构成 ISO 认证或合规审计结论。
- 证据状态：静态摘录
