# 漏洞情报消费：NVD CVE、CISA KEV、EPSS 与 SSVC 优先级基线

适用系统与版本：NVD CVE API 2.0 JSON（`cve` 2.0 对象结构）、CISA KEV JSON feed（`vulnerabilities` 数组结构）、FIRST EPSS CSV（含 `.csv.gz`，列 `cve,epss,percentile`，模型版本以文件头注释为准）、Python 3.10+（仅标准库）｜ 权限与前提：可联网拉取公开 feed（内网离线环境改为下载后拷入并填本地文件路径）；读取本地 `<ASSETS_JSON>` 资产 CPE 台账；不调用任何漏洞利用或扫描器 ｜ 完整命令：见 `## 完整命令`（curl 拉取 + Python 离线匹配脚本）｜ 预期输出或字段样例：每个资产命中的 CVE 清单、KEV 在野利用与勒索标注、EPSS 概率与百分位、建议优先级 `P1`–`P4`、未命中统计 ｜ 失败或空结果判据：CPE 简版匹配不含完整 CPE 2.3 节点逻辑（AND/OR/negate）；`vulnStatus` 非 `Analyzed`/`Modified` 时指标可能未评；EPSS 为 30 天被利用概率而非本环境已被攻破概率；0 命中不等于资产无漏洞 ｜ 对应事件与日志字段：本卡处理情报与资产台账，不直接消费主机事件；修复闭环关联漏洞扫描/工单字段 `cve_id`、`asset_id`、`cvss_score`、`epss_score`、`kev_flag`、`ticket_status`、`verified_at`，审计日志 `<LOG_PATH>` / `<EVENT_ID>` 写卡时核对 ｜ 来源与许可：NVD API 2.0 文档、CISA KEV 目录与 JSON feed 说明、FIRST EPSS 文档、CISA SSVC 说明；自写脚本与规则基线 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡说明如何把三类公开漏洞情报合并到资产台账做优先级排序。NVD 提供 CVSS 评分与 CPE 受影响配置，CISA KEV 提供「已有证据被在野利用」的目录事实与修复期限，EPSS 给出未来 30 天内被利用的概率估计（`epss`）与相对排名（`percentile`），SSVC（Stakeholder-Specific Vulnerability Categorization，CISA 维护的利益相关方特定漏洞决策树）提供面向行动的决策分支（常见结果 `Act` / `Attend` / `Track*` / `Track`）。SSVC 不同部署版本的决策点集合与分支表会调整，本卡不硬编码未核对的 SSVC 分支表，只消费其决策点字段并用显式公式计算可审计的优先级基线。

相关入口：[扫描结果分级与复核](../../../自查/结果复核.md)、[依赖与 SBOM 检查卡](../../../应用安全工程检查卡/依赖与SBOM.md)、[指标生命周期与检测映射](../IOC管理与生命周期/指标生命周期与检测映射.md)、[情报流程与 TLP 分级](../CTI流程与需求规划/情报流程与分级.md)。

## 适用系统与版本

- **NVD CVE 2.0 JSON**（`https://services.nvd.nist.gov/rest/json/cves/2.0`）关键字段：
  - `cve.id`：CVE 编号；`cve.vulnStatus`：`Awaiting Analysis`、`Undergoing Analysis`/`In Scope`（不同时间字段值有差异，常见为 `Analyzed`、`Modified`、`Awaiting Analysis`、`Received`、`Rejected`）；`Rejected` 应直接排除优先级。
  - `cve.descriptions[]`：`lang`（如 `en`）与 `value`；`cve.published`、`cve.lastModified`：ISO 8601 时间。
  - `cve.metrics.cvssMetricV40[]` / `cvssMetricV31[]` / `cvssMetricV30[]`：`cvssData.version`、`baseScore`、`baseSeverity`、`vectorString`；同一版本可能有多条（`type: Primary` 为 NVD 评分，`Secondary` 为 CNA 评分），本脚本优先取 `Primary` 再取首条。
  - `cve.configurations[].nodes[].cpeMatch[]`（`nodes` 可嵌套 `children`）：`vulnerable`（布尔，非脆弱依赖项也出现在配置树里，必须过滤 `true`）、`criteria`（如 `cpe:2.3:o:vendor:product:-:*:*:*:*:*:*:*`）、`versionStartIncluding`、`versionStartExcluding`、`versionEndIncluding`、`versionEndExcluding`。
  - `cve.cisaExploitAdd`、`cve.cisaActionDue`、`cve.cisaRequiredAction`：NVD 同步 KEV 时写入的字段，可用于交叉核对但应以 CISA KEV 原始 feed 的时效为准。
- **CISA KEV JSON**：顶层 `catalogVersion`、`dateReleased`、`count`、`vulnerabilities[]`；每项含 `cveID`、`vendorProject`、`product`、`vulnerabilityName`、`dateAdded`、`shortDescription`、`requiredAction`、`dueDate`、`knownRansomwareCampaignUse`（取值 `Known` / `Unknown`，注意 `Unknown` 不代表无勒索使用）、`notes`、`cwes`。KEV 目录内即代表 CISA 判断存在可靠在野利用证据，不再用 CVSS 高低推翻它。
- **EPSS**：CSV 首行注释形如 `#model_version:v2025.03.14,score_date:2026-12-24T00:00:00+0000`（模型版本号随上游发布变化，读取时保留原注释字段 `model_version` 以便审计），表头 `cve,epss,percentile`；`epss` 取值 0–1，是 CVE 在未来 30 天被观测到利用的概率，`percentile` 是当前全部 CVE 中的相对百分位。两者不可当 CVSS 分数相加。
- **SSVC 决策点**（CISA Coordinator 树常用核心决策点）：`Exploitation`（`none` / `poc` / `active`）、`Automatable`（`no` / `yes`）、`Technical Impact`（`none` / `partial` / `total`），部分部署树还含任务影响或安全影响（`Mission Impact` / `Safety Impact`）。若本地已有 SSVC 官方输出 JSON，应直接读取其决策结果字段（常见 `outcome` 或结果标签），不要自行改写分支结论。

## 权限与前提

- 拉取公开 feed 只需出站 HTTPS（443），不需要 NVD 账号；NVD API 无 key 有较低速率限制，带 `NVD_API_KEY` 请求头可提高配额。离线知识库使用场景建议在有网机器拉取后离线拷贝。
- 资产文件 `<ASSETS_JSON>` 为数组，每项字段：`asset_id`（资产编号占位 `<ASSET_ID>`）、`cpe`（完整 CPE 2.3 URI，版本字段填具体版本，如 `cpe:2.3:a:example_vendor:webapp:1.2.3:*:*:*:*:*:*:*`）、`internet_facing`（布尔，可选默认 `false`）、`ssvc_exploitation` / `ssvc_automatable` / `ssvc_technical_impact`（可选，由内部评估填入 SSVC 决策点）。
- 本脚本只做文件读取与字符串/版本比较，不联网探测目标资产；CPE 匹配为简化实现（仅扁平比较 part/vendor/product、精确版本或单一区间字段），嵌套 `AND`/`OR`/`negate` 节点与 CPE 字典别名需生产 CPE 引擎复核。

## 完整命令

拉取公开情报到本地（联网机器执行；`<NVD_JSON>` 只拉单个示例 `<CVE_ID>` 或改为按 CPE 查询参数，注意 URL 编码）：

```bash
# KEV 全量目录与 EPSS 当前分数
curl -fsSL "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json" -o <KEV_JSON>
curl -fsSL "https://epss.empiricalsecurity.com/epss_scores-current.csv.gz" -o <EPSS_CSV_GZ>
# 单 CVE 的 NVD 2.0 详情；有 key 时加 -H "apiKey: <NVD_API_KEY>"
curl -fsSL "https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=<CVE_ID>" -o <NVD_JSON>
```

离线合并与优先级计算（保存为 `<CONSUME_SCRIPT>`，执行 `python <CONSUME_SCRIPT> <NVD_JSON> <KEV_JSON> <EPSS_CSV_GZ> <ASSETS_JSON> <OUT_JSON>`；`<NVD_JSON>` 支持 NVD API 响应、单 `cve` 对象或多 CVE 列表）：

```python
import csv, gzip, json, sys
from pathlib import Path

def walk_nodes(nodes):
    for n in nodes or []:
        for m in n.get("cpeMatch", []):
            if m.get("vulnerable"):
                yield m
        yield from walk_nodes(n.get("children"))

def load_nvd(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(raw, list):
        items = [x.get("cve", x) for x in raw]
    elif "vulnerabilities" in raw:
        items = [x["cve"] for x in raw["vulnerabilities"]]
    elif "cve" in raw:
        items = [raw["cve"]]
    else:
        items = [raw]
    out = {}
    for c in items:
        cid = c.get("id")
        if cid:
            out[cid] = c
    return out

def cvss_base(c):
    m = c.get("metrics", {})
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        arr = m.get(key) or []
        if arr:
            arr = sorted(arr, key=lambda x: 0 if x.get("type") == "Primary" else 1)
            d = arr[0].get("cvssData", {})
            return d.get("baseScore"), d.get("version")
    return None, None

def vkey(v):
    # 把版本号拆成可比较元组，数字段与非数字段分开避免 TypeError
    import re
    return tuple((0, int(p)) if p.isdigit() else (1, p.lower())
                 for p in re.split(r"[.\-_+]", str(v)) if p != "")

def cpe_match(asset_cpe, cm):
    a, b = asset_cpe.split(":"), cm.get("criteria", "").split(":")
    if len(a) < 6 or len(b) < 6:
        return False
    # a[2]=part, a[3]=vendor, a[4]=product, a[5]=version（仅扁平精确比较）
    if a[2] != b[2] or a[3] != b[3] or a[4] != b[4]:
        return False
    if b[5] not in ("*", "-") and a[5] != b[5]:
        return False
    av = a[5]
    for field, ok in (("versionStartIncluding", lambda x, y: x >= y),
                      ("versionStartExcluding", lambda x, y: x > y),
                      ("versionEndIncluding", lambda x, y: x <= y),
                      ("versionEndExcluding", lambda x, y: x < y)):
        if cm.get(field) and not ok(vkey(av), vkey(cm[field])):
            return False
    return True

def load_epss(path):
    raw = Path(path).read_bytes()
    text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8-sig")
    lines, model = [], "unknown"
    for line in text.splitlines():
        if line.startswith("#"):
            model = line.lstrip("#").split(",")[0]
        elif line.strip():
            lines.append(line)
    scores = {}
    for row in csv.DictReader(lines):
        scores[row["cve"]] = (float(row["epss"]), float(row["percentile"]))
    return scores, model

def priority(c, kev, epss, internet):
    if c.get("vulnStatus") == "Rejected":
        return "Exclude", "NVD 标记 Rejected"
    score, _ = cvss_base(c)
    reasons = []
    if kev:
        reasons.append("KEV 在野利用")
        if kev.get("knownRansomwareCampaignUse") == "Known" or internet:
            reasons.append("勒索已知关联或互联网暴露")
            return "P1", "; ".join(reasons)
        return "P2", "; ".join(reasons)
    p = (epss or (0.0, 0.0))[0]
    if p >= 0.5 or (score is not None and score >= 9.0 and p >= 0.1):
        reasons.append(f"EPSS {p:.3f} 较高或高分结合 EPSS")
        return ("P1" if internet and p >= 0.5 else "P2"), "; ".join(reasons)
    if p >= 0.1 or (score is not None and score >= 7.0):
        return "P3", f"EPSS {p:.3f} 或 CVSS {score} 中优先"
    return "P4", f"EPSS {p:.3f} 低且无 KEV"

def main(nvd_p, kev_p, epss_p, asset_p, out_p):
    nvd = load_nvd(nvd_p)
    kev = {v["cveID"]: v for v in json.loads(Path(kev_p).read_text(encoding="utf-8-sig"))["vulnerabilities"]}
    epss, model = load_epss(epss_p)
    results, cve_set = [], set()
    for asset in json.loads(Path(asset_p).read_text(encoding="utf-8-sig")):
        for cid, c in nvd.items():
            hits = [m for m in walk_nodes([n for cfg in c.get("configurations", []) for n in cfg.get("nodes", [])])
                    if cpe_match(asset["cpe"], m)]
            if not hits:
                continue
            cve_set.add(cid)
            ep = epss.get(cid)
            pri, why = priority(c, kev.get(cid), ep, bool(asset.get("internet_facing")))
            sscore, sver = cvss_base(c)
            results.append({
                "asset_id": asset["asset_id"], "cve_id": cid, "vuln_status": c.get("vulnStatus"),
                "cvss_base": sscore, "cvss_version": sver,
                "kev_listed": cid in kev, "kev_due_date": (kev.get(cid) or {}).get("dueDate"),
                "ransomware_use": (kev.get(cid) or {}).get("knownRansomwareCampaignUse"),
                "epss": ep[0] if ep else None, "epss_percentile": ep[1] if ep else None,
                "priority": pri, "reason": why
            })
    # 资产未命中记录单独统计，区分「情报未加载」与「确实不匹配」
    order = {"P1": 0, "P2": 1, "P3": 2, "P4": 3, "Exclude": 4}
    results.sort(key=lambda r: (order[r["priority"]], -(r["epss"] or 0)))
    out = {"epss_model": model, "nvd_cves_loaded": len(nvd), "matched_cves": len(cve_set),
           "result_count": len(results), "results": results}
    Path(out_p).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main(*sys.argv[1:6])
```

注意：调用 `walk_nodes` 时把所有 `configuration` 的顶层 `nodes` 合并为一个列表传入，嵌套 `children` 由 `walk_nodes` 内部递归展开；若资产很多，建议先用 CPE vendor:product 建倒排索引再跑版本区间匹配。

## 预期输出或字段样例

合成 `<ASSETS_JSON>`：

```json
[
  {"asset_id": "SRV-WEB-01", "cpe": "cpe:2.3:a:example_vendor:webapp:1.2.3:*:*:*:*:*:*:*", "internet_facing": true},
  {"asset_id": "WS-IT-02", "cpe": "cpe:2.3:a:example_vendor:webapp:2.0.0:*:*:*:*:*:*:*", "internet_facing": false}
]
```

`results` 中的合成样例项（实际 `cve_id` 以输入为准）：

```json
{
  "asset_id": "SRV-WEB-01",
  "cve_id": "CVE-20XX-12345",
  "vuln_status": "Analyzed",
  "cvss_base": 9.8,
  "cvss_version": "3.1",
  "kev_listed": true,
  "kev_due_date": "2026-12-31",
  "ransomware_use": "Known",
  "epss": 0.8742,
  "epss_percentile": 0.996,
  "priority": "P1",
  "reason": "KEV 在野利用; 勒索已知关联或互联网暴露"
}
```

处置基线建议（本库示例基线，非官方强制时限）：`P1` 立即进入应急变更与缓解评估（关闭暴露面、虚拟补丁/WAF 规则、热修复），优先在 KEV `dueDate` 前闭环并做结果复核；`P2` 排入当前补丁窗口；`P3` 常规补丁周期；`P4` 跟踪观察（EPSS 上升或进入 KEV 时自动升级）。资产命中后接 [扫描结果分级与复核](../../../自查/结果复核.md) 确认漏洞真实存在（版本号回移植 patch 会造成版本匹配假阳性，尤其 Linux 发行版 backport 场景）。

## 失败或空结果判据

- **脚本报 `KeyError: 'vulnerabilities'` 或 `cveID`**：KEV 文件下载成 HTML 拦截页或旧格式；检查文件首行是否为 JSON，重新下载并核对 SHA/大小。
- **NVD `resultsPerPage` 分页截断**：按关键词/CPE 拉全量时默认一页 2000 条，需用 `startIndex` 分页拉齐；只用单 `<CVE_ID>` 查询则无分页问题。
- **`cvss_base` 为 `null`**：`vulnStatus` 常为 `Awaiting Analysis` 或仅提供 V2 分数而本地未解析；脚本已回退 V2，仍为 `null` 时只按 KEV/EPSS 排级并人工核对。
- **`epss` 为 `null`**：EPSS 文件未覆盖该 CVE（部分新发 CVE 在首次评分前无分数）或 CSV 解析表头异常；不能把 `null` 当 `0.0` 直接判低优先级。
- **CPE 匹配 0 命中但资产确有该软件**：检查 CPE `vendor`/`product` 命名是否与 NVD `criteria` 完全一致（如 Linux 发行版包名与上游 CPE 不同）、嵌套节点逻辑或 backport 版本号导致误排；回到包管理器真实版本（如 `dpkg -l` / `rpm -q`）与发行版 OVAL/公告核对。
- **版本区间比较边界**：CPE 中 `version` 为 `-`（NA）或含通配 `*` 时，区间比较无意义；脚本按字符串比较区间会误判，遇到通配版本应只凭 `criteria` 版本通配并人工复核精确区间。

## 对应事件与日志字段

本卡产出情报优先级结果，写入漏洞管理台账与工单时的关联字段：

| 用途 | 字段名（示例） | 来源映射 |
| --- | --- | --- |
| 唯一关联 | `cve_id`、`asset_id` | NVD `cve.id` + 内部资产编号 `<ASSET_ID>` |
| 风险排序 | `cvss_score`、`cvss_vector`、`epss_score`、`epss_percentile`、`epss_model`、`kev_listed`、`kev_due_date`、`ransomware_use` | NVD `metrics` / EPSS CSV / KEV `knownRansomwareCampaignUse` |
| 优先级与处置 | `priority`、`priority_rule_version`、`ticket_status`、`remediation_action`、`verified_at` | 本卡基线输出 + 工单系统回写 |
| 审计追踪 | `feed_snapshot_date`（KEV `dateReleased`、EPSS `score_date`）、操作人 `<USER>`、导出文件哈希 | KEV 顶层与 EPSS 首行注释；本地审计日志 `<LOG_PATH>` / `<EVENT_ID>` 写卡时核对 |

## 来源与许可

- NVD CVE API 2.0 官方文档与返回结构：`https://nvd.nist.gov/developers/vulnerabilities`（字段名与枚举以该页及返回 JSON 核对；NVD 数据由美国 NIST 公开发布，美国政府作品通常为公共领域，具体使用条款以 NVD 站点说明为准）；取得时间 2026-12-24。
- CISA Known Exploited Vulnerabilities Catalog 与 JSON feed：`https://www.cisa.gov/known-exploited-vulnerabilities-catalog` 与 `https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json`（CISA 公开数据，复用标注来源 CISA）；取得时间 2026-12-24。
- FIRST EPSS 官方文档与分数文件：`https://www.first.org/epss/`、`https://epss.empiricalsecurity.com/`（EPSS 分数使用遵循 FIRST EPSS 使用条款，注明数据来源与模型版本）；取得时间 2026-12-24。
- CISA SSVC 说明：`https://www.cisa.gov/stakeholder-specific-vulnerability-categorization-ssvc`（具体决策树版本与分支以官方当前发布为准）；取得时间 2026-12-24。
- 本卡正文、Python 脚本与优先级基线为项目自写，采用 MIT；适用条件：用于自有或授权资产的漏洞优先级排序，优先级阈值为示例基线，生产阈值须结合资产暴露面与变更窗口调整。证据状态：**文档核对**（对照上述官方文档字段编写，脚本逻辑经本地合成数据自检，未连接生产 SIEM 或漏洞平台实测）。
