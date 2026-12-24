# ATT&CK Navigator Layer 工程：v4.5 结构、Sigma 覆盖回填与合法性检查卡

适用系统与版本：MITRE ATT&CK Navigator **layer format v4.5**（上游规范提交 `a7496a7a5a1e70c4fee64342a81bf1cc6388e55f`，Navigator 应用版本 `5.3.2`，对应 ATT&CK 基准 `v20.2`；旧 `layer` 4.4 等版本字段不混写）；脚本运行需 Python 3.10+，`from-sigma` 子命令需 PyYAML（`pip install pyyaml`），`validate` 子命令仅用标准库 ｜ 权限与前提：读取本地 `<LAYER_JSON>`、可选的本地 ATT&CK STIX bundle `<STIX_JSON>`、本地 Sigma 规则目录 `<SIGMA_DIR>`；脚本只写指定输出 JSON，不访问 Navigator 网站、不上传 layer、不执行任何 Sigma 规则；若 STIX 全量 bundle 超过 5 MB 单文件上限，放在库外工作目录只读引用，不拷入知识库 ｜ 完整命令：见 `## 完整命令`（Python 双脚色 CLI：`validate` 合法性检查、`from-sigma` Sigma 覆盖回填生成 layer）｜ 预期输出或字段样例：校验输出 `layer_count`/`error_count`/`warning_count`/`errors[]`/`warnings[]`（有错时退出码 1）；回填输出覆盖技术数与解析失败文件清单，并生成 `layers/spec/v4.5` 兼容 JSON ｜ 失败或空结果判据：`versions` 子对象缺 `layer="4.5"` 或 `navigator<4.9.0` 为错误；`domain="cloud-attack"` 非法（Cloud 是 `enterprise-attack` 加平台过滤）；STIX 中 `revoked`/`deprecated` 技术报错；Sigma 0 标签命中表示 tags 未按 `attack.tXXXX` 写或规则被 `status` 过滤；`validate` 只校验语法与 STIX 映射，不证明规则在真实环境能检出 ｜ 对应事件与日志字段：layer 本身非主机事件；工程治理审计字段 `techniqueID`、`tactic`、`score`、`enabled`、`comment`、`versions.attack`、`domain`、`filters.platforms`、`metadata`；规则库来源字段 `sigma_rule.title`、`sigma_rule.id`、`sigma_rule.status`、`sigma_rule.tags`；SIEM 侧覆盖核对事件/日志 `<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：ATT&CK Navigator `layers/spec/v4.5/layerformat.md`（Apache-2.0，本地已归档）与 `filter.ts`（Apache-2.0，本地已归档）、MITRE ATT&CK STIX（MITRE ATT&CK 许可）、Sigma 规则规范；自写正文与脚本 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡承接 ATT&CK 四矩阵与 Navigator 示例（见 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) §1.5），把 layer 文件落到可离线校验的工程流程。上游原文直接引用本地归档：
- [layerformat.md](../../../红队与对抗/方法论/ATT&CK/上游原文/attack-navigator/layers/spec/v4.5/layerformat.md)（v4.5 格式定义）
- [filter.ts](../../../红队与对抗/方法论/ATT&CK/上游原文/attack-navigator/nav-app/src/app/classes/filter.ts)（Navigator 前端平台过滤器实现）
- [LICENSE.txt](../../../红队与对抗/方法论/ATT&CK/上游原文/attack-navigator/LICENSE.txt)（Apache-2.0）

## 适用系统与版本

### 1. v4.5 顶层字段与约束（按本地归档 `layerformat.md` 行号）

| 字段 | 类型 / 必填 | 规范位置与默认值 | 工程注意事项 |
| --- | --- | --- | --- |
| `name` | String，**必填** | `:9` | 非空字符串；文件名建议体现矩阵域与 ATT&CK 版本 |
| `description` | String，可选 | `:10`，默认 `""` | 写清评分口径（是「规则数」还是「实测覆盖率」），避免读图人把 score 当检测成功率 |
| `domain` | String，**必填** | `:11` | 仅 `enterprise-attack`、`mobile-attack`、`ics-attack`；**没有 `cloud-attack`**——Cloud 是 `enterprise-attack` 加 `filters.platforms`（见四矩阵目录 §1.3） |
| `versions` | Object，可选（但一旦写出子键即受约束） | `:8`、`:39-41` | 写出 `versions` 时：`layer` 必填且必须 `"4.5"`，`navigator` 必填且 **≥ `"4.9.0"`**；`attack` 可选（省略默认当前版本，跨版本工程建议显式写如 `"20.2"`） |
| `customDataURL` | String，可选 | `:12` | 自定义 STIX 集合 URL；离线环境只作元数据记录，Navigator 打开时若离线无法取回该 URL 不影响 `techniques` 内联标注，但 `domain.platforms` 来源会受影响 |
| `filters.platforms` | String 数组，可选 | `:33` | 见下方「平台名版本陷阱」 |
| `sorting` | Number，可选 | `:14`，默认 `0` | `0` 名称升序、`1` 名称降序、`2` 分数升序、`3` 分数降序 |
| `layout` | Object，可选 | `:97-103` | `layout`：`side`/`flat`/`mini`（注意 `:97` 原文默认值印作 `"side'` 是排版引号笔误，实际写 `"side"`）；`aggregateFunction`：`average`/`min`/`max`/`sum`；`expandedSubtechniques`：`none`/`all`/`annotated`；`countUnscored` 布尔默认 `false`（false 时未评分技术不计入聚合分母） |
| `hideDisabled` | Boolean，可选 | `:16`，默认 `false` | `true` 直接隐藏 `enabled:false` 的技术，`false` 置灰显示 |
| `techniques` | Technique 数组，可选 | `:17`、`:49-57` | 见下方 Technique 字段表 |
| `gradient` | Gradient 对象，可选 | `:18`、`:62-64` | 省略默认红到绿、`minValue=0`、`maxValue=100`；若显式写：`colors` 必填且 **至少 2 个**十六进制颜色、`minValue` 必填、`maxValue` 必填且 **`maxValue > minValue`** |
| `legendItems` | LegendItem 数组，可选 | `:69-70` | 每项 `{label, color}` 两者均必填；用于图例文字说明（如「绿色=已实测覆盖，红色=仅有规则未实测」），弥补单一连续色阶无法区分「已验证」与「未验证」的问题 |
| `metadata` / `links` | 数组，可选 | `:72-92` | `metadata` 元素为 `{name, value}` 或分隔项 `{"divider": true}`；`links` 元素为 `{label, url}`，且 **`url` 必须带协议前缀**（如 `https://`，`:84`） |
| `showTacticRowBackground` / `tacticRowBackground` | Boolean / String，可选 | `:20-21` | 前者为 `true` 时才用后者颜色画战术行底色 |
| `selectTechniquesAcrossTactics` 等三个选择开关 | Boolean，可选 | `:22-24` | 控制界面点选行为，不影响覆盖分数本身 |

### 2. Technique 对象关键字段（`:49-57`）

- `techniqueID`（**必填**）：`"T####"` 或子技术 `"T####.###"`（4 位主编号、3 位子编号后缀）。
- `tactic`（可选）：战术的 **shortname**（如 `lateral-movement`、`defense-impairment`），不是 `TA0008` 这种 ID。省略 `tactic` 时，Navigator 会把该标注显示在这项技术所属的**全部战术列**下（`:50`）——跨战术通用技术回填时省略 `tactic` 最省事，但专门统计某战术覆盖时必须核对 `tactic` 确实属于该技术。
- **v20.2 战术改名陷阱**：Enterprise 在 v18.1 中 `TA0005` 叫 `defense-evasion`，v19 起改为 **`stealth`**，并新增 `defense-impairment`（`TA0112`）。本地 `layerformat.md` 自带示例 `:155` 还写着 `"tactic": "defense-evasion"`，那是按 ATT&CK `18` 写的示例；在 `versions.attack="20.2"` 的 Enterprise 数据里写 `defense-evasion` 会找不到对应战术列（Mobile v20.2 中 `TA0030` 仍叫 `defense-evasion`）。跨版本细节以 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) §1.2–1.4 为准。
- `score`（可选）：数值；**省略表示 `unscored`**（不参与 gradient 着色，`:53`）。这与写 `score: 0` 不同：`0` 会按 gradient 最低分着色并（视 `countUnscored` 与聚合方式）参与统计。Sigma 未覆盖的技术应直接不写进 `techniques` 或省略 `score`，不要把未覆盖写成 `score:0` 后又按「有分即覆盖」统计。
- `color`（可选）：显式颜色会**覆盖** `score` 经 gradient 算出的颜色（`:54`）。
- `enabled`（可选）：布尔，默认 `true`。
- `showSubtechniques`（可选）：默认 `false`，仅对有子技术的技术有效。

### 3. `filters.platforms` 的平台名版本陷阱（规范表 vs 源码）

本地 `layerformat.md:33` 列出的 Enterprise 合法平台仍是旧命名：`"PRE", "Windows", "Linux", "macOS", "Network", "AWS", "GCP", "Azure", "Azure AD", "Office 365", "SaaS"`；而 ATT&CK v20.2 STIX `x_mitre_platforms` 实际平台名已变为 `Network Devices`、`IaaS`、`Identity Provider`、`Office Suite`、`Containers` 等（见 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) §1.3）。

看本地源码 [filter.ts](../../../红队与对抗/方法论/ATT&CK/上游原文/attack-navigator/nav-app/src/app/classes/filter.ts) `:83-100` 的 `backwards_compatibility_mappings`：前端**只**做了以下向后兼容映射——
- 小写名称转规范大小写：`android→Android`、`ios→iOS`、`windows→Windows`、`linux→Linux`、`mac→macOS`；
- `AWS→IaaS`、`GCP→IaaS`、`Azure→IaaS`。

它**没有**把 `Office 365` 映射为 `Office Suite`、没有 `Azure AD→Identity Provider`、也没有 `Network→Network Devices`。因此按旧规范表写 `"filters": {"platforms": ["Office 365", "Network"]}` 时，前端会原样拿这两个字符串去和数据域的 `domain.platforms` 比对，结果过滤出 0 项技术（表现为矩阵一片空白）。**工程结论：写 v20.2 layer 时 `filters.platforms` 一律使用 STIX 数据域里的实际平台名**（如 `Windows`、`Linux`、`IaaS`、`Office Suite`、`Identity Provider`、`Network Devices`），不要用 `layerformat.md:33` 的旧平台名照抄。

### 4. Sigma 覆盖回填口径与多 layer 文件

- Sigma 规则通过 `tags` 表达 ATT&CK 映射，典型形式为 `attack.t1059.001`（技术/子技术）和 `attack.execution`（战术标签，不含技术号）。回填脚本只提取匹配 `^attack\.(t\d{4}(\.\d{3})?)$`（忽略大小写）的标签并转大写 `T...`；纯战术标签不产 techniqueID。
- `status` 为 `deprecated` 或 `unsupported` 的规则默认跳过（避免拿已废弃规则撑覆盖率）；`experimental` 规则是否计入由团队基线决定——本脚本计入并在 `description` 中声明口径，严谨矩阵可在脚本 `status` 过滤处排除 `experimental`。
- 打分公式（示例，可改）：`score = min(命中规则数 * 20, 100)`，仅衡量「有多少条规则挂了这个标签」，**不代表**这些规则在该环境日志源齐全、调优后仍有效；要表达实测通过率，应把 `score` 换成紫队验证通过率并改 `description` 与 `legendItems`。
- 多 layer 文件：v4.5 支持顶层 JSON **数组**，每个元素是一个完整 layer 对象（`layerformat.md:2`、`:229` 起示例）；下载的多个 layer 合并导出就是这种结构，本卡 `validate` 同时支持单个对象与数组两种顶层结构。

## 权限与前提

- 离线运行，不联网访问 Navigator 或 MITRE CTI 仓库；`validate` 仅用 Python 标准库，`from-sigma` 额外 `import yaml`（PyYAML 6.x）。
- `<STIX_JSON>` 可选，传入本地 `enterprise-attack.json`（或含 `attack-pattern` 的 bundle）后，`validate` 会额外核对 `techniqueID` 是否存在于 `external_references`（`source_name` 不限定为 mitre-attack 时可放宽，本脚本按格式匹配所有外部引用 `external_id`）、是否 `revoked`/`x_mitre_deprecated`、`tactic` 是否在该技术 `mitre-attack` kill chain 的 `phase_name` 集合内。不传 `<STIX_JSON>` 时只做 schema 层校验，不会发现「格式正确但编号不存在」或「编号已撤销」的问题。
- 退出码：`validate` 发现 `error_count > 0` 返回 `1`（可用于 CI 卡口），只有 warning 或无错返回 `0`；`from-sigma` 成功返回 `0`（个别 YAML 解析失败只记入 `parse_errors`，若要求零失败应检查 `parse_error_count`）。

## 完整命令

依赖安装（仅 `from-sigma` 需要，内网离线环境提前准备 wheel 包）：

```bash
python -m pip install pyyaml
```

保存为 `<NAV_SCRIPT>`（UTF-8 编码），两个子命令用法：
- `python <NAV_SCRIPT> validate <LAYER_JSON> [<STIX_JSON>]`
- `python <NAV_SCRIPT> from-sigma <SIGMA_DIR> <OUT_LAYER_JSON> [ATTACK_VERSION]`（`ATTACK_VERSION` 默认 `20.2`，按规则库目标 ATT&CK 版本传入）

```python
import json, re, sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None  # validate 子命令不依赖 yaml，缺库时仍可用

DOMAIN_OK = {"enterprise-attack", "mobile-attack", "ics-attack"}
ID_RE = re.compile(r"^T\d{4}(?:\.\d{3})?$")
SIGMA_TAG_RE = re.compile(r"^attack\.(t\d{4}(?:\.\d{3})?)$", re.I)
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")
URL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")

def ver_tuple(s):
    # 把 "5.3.2" / "4.9" 转成 (主, 次, 补丁) 三元组比较，避免字符串 "4.10" < "4.9"
    nums = []
    for part in str(s).split("."):
        m = re.match(r"^\d+", part)
        nums.append(int(m.group(0)) if m else 0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])

def validate_layers(data, stix_path=None):
    errors, warnings = [], []
    layers = data if isinstance(data, list) else [data]
    stix_map = None
    if stix_path:
        bundle = json.loads(Path(stix_path).read_text(encoding="utf-8-sig"))
        stix_map = {}
        for o in bundle.get("objects", []):
            if o.get("type") != "attack-pattern":
                continue
            for ref in o.get("external_references", []):
                eid = str(ref.get("external_id", ""))
                if ID_RE.match(eid):
                    stix_map[eid] = o  # 同一 ID 多条时后写覆盖（正常 bundle 同 ID 唯一）

    for li, layer in enumerate(layers):
        tag = f"layers[{li}]"
        if not isinstance(layer, dict):
            errors.append(f"{tag}: 不是 JSON 对象")
            continue
        if not isinstance(layer.get("name"), str) or not layer["name"].strip():
            errors.append(f"{tag}: 缺少非空字符串 name")
        if layer.get("domain") not in DOMAIN_OK:
            errors.append(f"{tag}: domain 非法：{layer.get('domain')!r}（仅 enterprise-attack / mobile-attack / ics-attack）")
        v = layer.get("versions")
        if v is not None:
            if not isinstance(v, dict):
                errors.append(f"{tag}: versions 必须是对象")
            else:
                if v.get("layer") != "4.5":
                    errors.append(f"{tag}: versions.layer 必须为 '4.5'")
                if not v.get("navigator"):
                    errors.append(f"{tag}: 提供 versions 时 versions.navigator 必填")
                elif ver_tuple(v["navigator"]) < (4, 9, 0):
                    errors.append(f"{tag}: versions.navigator 必须 >= 4.9.0")
        g = layer.get("gradient")
        if g is not None:
            if not isinstance(g, dict):
                errors.append(f"{tag}: gradient 必须是对象")
            else:
                colors = g.get("colors")
                if (not isinstance(colors, list) or len(colors) < 2
                        or not all(isinstance(c, str) and HEX_RE.match(c) for c in colors)):
                    errors.append(f"{tag}: gradient.colors 须为至少 2 个 #RRGGBB（或 #RRGGBBAA）颜色")
                mn, mx = g.get("minValue"), g.get("maxValue")
                if (not isinstance(mn, (int, float)) or isinstance(mn, bool)
                        or not isinstance(mx, (int, float)) or isinstance(mx, bool) or not mx > mn):
                    errors.append(f"{tag}: 要求 gradient.maxValue > gradient.minValue 且均为数值")
        techs = layer.get("techniques", [])
        if not isinstance(techs, list):
            errors.append(f"{tag}: techniques 必须是数组")
            techs = []
        seen = set()
        for ti, t in enumerate(techs):
            tt = f"{tag}.techniques[{ti}]"
            if not isinstance(t, dict):
                errors.append(f"{tt}: 不是对象")
                continue
            tid = t.get("techniqueID")
            if not isinstance(tid, str) or not ID_RE.match(tid):
                errors.append(f"{tt}: techniqueID 格式非法：{tid!r}（应形如 T1059 或 T1059.001）")
                continue
            key = (tid, t.get("tactic"))
            if key in seen:
                warnings.append(f"{tt}: 重复 (techniqueID, tactic) = {key}，同一格标注可能互相覆盖")
            seen.add(key)
            if "score" in t and (not isinstance(t["score"], (int, float)) or isinstance(t["score"], bool)):
                errors.append(f"{tt}: score 必须为数值（未评分请省略 score 字段）")
            if t.get("color"):
                if not (isinstance(t["color"], str) and HEX_RE.match(t["color"])):
                    warnings.append(f"{tt}: color={t.get('color')!r} 非 #RRGGBB/#RRGGBBAA，确认 Navigator 是否支持")
            if "enabled" in t and not isinstance(t["enabled"], bool):
                errors.append(f"{tt}: enabled 必须为布尔值")
            for lk in t.get("links") or []:
                if isinstance(lk, dict) and not URL_RE.match(str(lk.get("url", ""))):
                    errors.append(f"{tt}: links.url 缺少协议前缀（如 https://）：{lk.get('url')!r}")
            if stix_map is not None:
                o = stix_map.get(tid)
                if o is None:
                    errors.append(f"{tt}: {tid} 不在给定 STIX 数据集的 attack-pattern 中（可能编号写错或跨矩阵混用）")
                else:
                    if o.get("revoked") or o.get("x_mitre_deprecated"):
                        errors.append(f"{tt}: {tid} 在该 ATT&CK 版本中已 revoked 或 deprecated，请核对改号迁移")
                    tac = t.get("tactic")
                    if tac:
                        phases = {p.get("phase_name") for p in o.get("kill_chain_phases", [])
                                  if p.get("kill_chain_name") == "mitre-attack"}
                        if phases and tac not in phases:
                            errors.append(f"{tt}: tactic={tac!r} 不在 {tid} 的战术归属 {sorted(phases)} 内")
    return {"layer_count": len(layers), "error_count": len(errors), "warning_count": len(warnings),
            "errors": errors, "warnings": warnings}

def from_sigma(sigma_dir, attack_ver="20.2"):
    if yaml is None:
        raise SystemExit("from-sigma 子命令需要 PyYAML：python -m pip install pyyaml")
    counts, titles, parse_errors = {}, {}, []
    files = sorted({p for ext in ("*.yml", "*.yaml") for p in Path(sigma_dir).rglob(ext)})
    for p in files:
        try:
            doc = yaml.safe_load(p.read_text(encoding="utf-8-sig"))
        except Exception as ex:
            parse_errors.append({"file": str(p), "error": str(ex)})
            continue
        if not isinstance(doc, dict) or str(doc.get("status", "")).lower() in ("deprecated", "unsupported"):
            continue
        for tg in doc.get("tags") or []:
            m = SIGMA_TAG_RE.match(str(tg).strip())
            if m:
                tid = m.group(1).upper()
                counts[tid] = counts.get(tid, 0) + 1
                titles.setdefault(tid, []).append(str(doc.get("title", p.stem))[:60])
    techniques = []
    for tid in sorted(counts):
        c = counts[tid]
        sample = ", ".join(titles[tid][:3])
        # 故意省略 tactic，让标注落在该技术所属全部战术下；需要按战术拆分覆盖时另行展开
        techniques.append({
            "techniqueID": tid,
            "score": min(c * 20, 100),
            "enabled": True,
            "comment": f"sigma_rules={c}; sample={sample}"
        })
    layer = {
        "name": f"Sigma coverage (ATT&CK {attack_ver})",
        "versions": {"attack": str(attack_ver), "navigator": "5.3.2", "layer": "4.5"},
        "domain": "enterprise-attack",
        "description": "score=min(rule_count*20,100)，统计含 experimental 规则，非实测命中率；未覆盖技术未写入 techniques（unscored）。",
        "sorting": 3,
        "layout": {"layout": "side", "showID": True, "showName": True, "aggregateFunction": "average"},
        "techniques": techniques,
        "gradient": {"colors": ["#ff6666", "#ffe766", "#8ec843"], "minValue": 0, "maxValue": 100},
        "legendItems": [
            {"label": "Score 0-20: 1 条规则（未验证实战检出）", "color": "#ff6666"},
            {"label": "Score 100: 5 条及以上规则", "color": "#8ec843"}
        ]
    }
    return layer, parse_errors, len(files)

def main():
    cmd = sys.argv[1]
    if cmd == "validate":
        data = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig"))
        res = validate_layers(data, sys.argv[3] if len(sys.argv) > 3 else None)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        sys.exit(1 if res["error_count"] else 0)
    elif cmd == "from-sigma":
        layer, perrs, total = from_sigma(sys.argv[2], sys.argv[4] if len(sys.argv) > 4 else "20.2")
        Path(sys.argv[3]).write_text(json.dumps(layer, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"written": sys.argv[3], "scanned_files": total,
                          "covered_techniques": len(layer["techniques"]),
                          "parse_error_count": len(perrs), "parse_errors": perrs},
                         ensure_ascii=False, indent=2))
        sys.exit(0)
    else:
        raise SystemExit("用法: validate <LAYER_JSON> [STIX_JSON] | from-sigma <SIGMA_DIR> <OUT_LAYER_JSON> [ATTACK_VERSION]")

if __name__ == "__main__":
    main()
```

参数就地说明：
- `yaml.safe_load` 把每个 Sigma `.yml` 解析为字典，`tags` 与 `status` 直接读顶层键；`.yaml` 与 `.yml` 后缀都扫描，文件名重复不影响（集合去重的是 `Path` 完整路径）。
- `validate` 中 `ID_RE` 强制 4 位技术号与 3 位子技术号，漏掉少于 3 位后缀的脏数据会在 STIX 比对前先报格式错误。

## 预期输出或字段样例

1. 合法 layer 示例（对应 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) §1.5 风格，使用 v20.2 的 `defense-impairment` shortname）：

```json
{
  "name": "终端覆盖样例层",
  "versions": {"attack": "20.2", "navigator": "5.3.2", "layer": "4.5"},
  "domain": "enterprise-attack",
  "filters": {"platforms": ["Windows", "IaaS"]},
  "layout": {"layout": "side", "showID": true, "showName": true},
  "techniques": [
    {"techniqueID": "T1059", "score": 80, "comment": "4 条启用规则，未含紫队实测加权"},
    {"techniqueID": "T1685", "tactic": "defense-impairment", "score": 40}
  ],
  "gradient": {"colors": ["#ff6666", "#ffe766", "#8ec843"], "minValue": 0, "maxValue": 100}
}
```

`validate <LAYER_JSON>` 无 STIX 校验时的合成输出：

```json
{
  "layer_count": 1,
  "error_count": 0,
  "warning_count": 0,
  "errors": [],
  "warnings": []
}
```

2. 非法示例触发输出（合成错误 layer：含旧撤销号 `T1562`、`tactic` 与阶段不符、`versions.navigator` 过低、gradient 上下限颠倒、`links.url` 无协议）：典型 `errors` 条目如
- `layers[0].techniques[0]: T1562 在该 ATT&CK 版本中已 revoked 或 deprecated，请核对改号迁移`（传入 v20.2 STIX 时；不传 STIX 时不报这条，体现提供 `<STIX_JSON>` 的必要性）
- `layers[0]: 要求 gradient.maxValue > gradient.minValue 且均为数值`
- `layers[0]: versions.navigator 必须 >= 4.9.0`

3. `from-sigma` 控制台输出样例（合成值）：

```json
{
  "written": "<OUT_LAYER_JSON>",
  "scanned_files": 12,
  "covered_techniques": 5,
  "parse_error_count": 0,
  "parse_errors": []
}
```

## 失败或空结果判据

- **`validate` 退出码 1**：读取 JSON 中的 `errors` 数组逐条改。常见根因：
  - `domain 非法`：把 `cloud-attack` 当域写了；改为 `domain="enterprise-attack"` 并设 `filters.platforms`（注意用 v20.2 平台名）。
  - `tactic=... 不在 ... 战术归属内`：跨矩阵同名战术混淆（Mobile 的 `TA0030` shortname 与旧 Enterprise `defense-evasion` 混写，或填了 `TA0008` 编号而非 `lateral-movement` shortname）；或者该层混装了其他 ATT&CK 版本的 `tactic`（如 v20.2 下用 `defense-evasion` 代替 `stealth`）。若是通用技术跨多战术标注，直接**删掉该项 `tactic` 字段**让 Navigator 落在全部所属战术下，或按正确 shortname 修正。
  - `已 revoked 或 deprecated`：Sigma 规则 tags 或旧 layer 仍引用旧编号（如 `T1562.001`）。**不要机械改数字**——先查 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) §1.4 的新旧编号映射表确认语义对应（如 `T1562.001`→`T1685`，而 `T1562.002`→`T1685.001`），并同步改 Sigma 规则 `tags` 本身再重新回填。
- **`from-sigma` 后 `covered_techniques: 0` 且 `scanned_files > 0`**：
  1. 规则 YAML 没写 `tags`，或 tags 写成完整 ATT&CK URL 字符串（如 `https://attack.mitre.org/techniques/T1059/`）而不是 `attack.t1059` 简写；先统一规则库 tags 规范。
  2. 全部规则 `status` 被标成 `deprecated`/`unsupported` 被跳过；抽查 `status` 字段。
  3. `scanned_files: 0`：`<SIGMA_DIR>` 传错或规则是 `.yaml` 大写扩展名（Windows 下 `rglob` 大小写行为与 Linux 不同；Linux 上 `.YML` 不匹配 `*.yml`），确认实际扩展名。
- **`parse_error_count > 0`**：某 `.yml` 文件 YAML 语法错误或含多文档 `---`（`yaml.safe_load` 对多文档 YAML 会抛 `ComposerError`，Sigma 规则标准是一文件一规则单文档）；打开 `parse_errors[].file` 对应文件修正。
- **Navigator 网页导入后平台过滤为空**：核对 `filters.platforms` 是否用了 `Office 365`/`Network`/`Azure AD` 等旧名（见上文 §3 源码分析）；改成 `Office Suite`/`Network Devices`/`Identity Provider`，并确认 `domain` 与数据集一致。
- **layer 显示全灰或大部分格子无颜色**：检查是否给未覆盖技术写了 `score: 0` 又设了低分同色 gradient，或相反漏写 `score`（无 `score` 默认不着色，这是预期行为而非 bug）。

## 对应事件与日志字段

Navigator layer 是静态矩阵标注文件，本身不产生事件 ID；它连接的下游观测面如下：

| 环节 | 字段 / 来源 | 落点说明 |
| --- | --- | --- |
| layer 文件治理字段 | `name`、`description`、`domain`、`versions.attack`、`versions.layer`、`metadata`（`{name,value}`，可存 `owner`、`last_reviewed`、`stix_commit`） | 在 layer 的 `metadata` 写来源 STIX 提交哈希与生成日期，方便半年后复核对应的是哪版 ATT&CK |
| 单元格标注字段 | `techniqueID`、`tactic`、`score`、`enabled`、`color`、`comment`、`links[].url` | `links` 可挂内部规则仓库只读路径说明（离线环境外链打不开属正常，URL 仍须带 `https://` 等协议前缀满足格式） |
| Sigma 规则侧字段 | `id`、`title`、`status`、`tags`（`attack.tXXXX[.YYY]`、`attack.<tactic_shortname>`）、`logsource.product`/`category`/`service` | 标签→`techniqueID`；`logsource`→遥测前提核对（规则挂在 tag 下但对应日志源未接入时，矩阵分数会虚高，须与 [遥测覆盖与盲区](../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 一起核对） |
| 覆盖矩阵复核记录 | `<LOG_PATH>`、`<EVENT_ID>`（写卡时核对） | layer 覆盖审计属于变更/配置记录，不是 Windows/Sysmon 固定事件 ID；若 SIEM 保存规则启用与导入日志，按 SIEM 自身审计字段检索 `layer_hash` 或规则 `id` |

## 来源与许可

- 上游格式规范：`mitre-attack/attack-navigator`，提交 `a7496a7a5a1e70c4fee64342a81bf1cc6388e55f`，文件 `layers/spec/v4.5/layerformat.md` 与 `nav-app/src/app/classes/filter.ts`，来源 `https://github.com/mitre-attack/attack-navigator`；本地归档副本（含行号引用）：[layerformat.md](../../../红队与对抗/方法论/ATT&CK/上游原文/attack-navigator/layers/spec/v4.5/layerformat.md)、[filter.ts](../../../红队与对抗/方法论/ATT&CK/上游原文/attack-navigator/nav-app/src/app/classes/filter.ts)；许可 Apache-2.0（[LICENSE.txt](../../../红队与对抗/方法论/ATT&CK/上游原文/attack-navigator/LICENSE.txt)，独立归档，不并入本卡 MIT 内容）；取得时间 2026-12-24。
- ATT&CK 数据版本参照：`mitre-attack/attack-stix-data` `v20.2`（提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`），来源 `https://github.com/mitre-attack/attack-stix-data`；许可 MITRE ATT&CK 许可（库内归档见 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md) 文末许可说明），平台名与战术 shortname 版本差异参照四矩阵目录 §1.2–1.4；取得时间 2026-12-24。
- Sigma 规则规范（`tags`、`status` 字段）：SigmaHQ 官方规范文档 `https://sigmahq.io/docs/`（具体字段说明以当前版本规范核对）；库内相关字段说明见 [Sigma 规则结构](../../检测工程与证据/规则工程/Sigma规则结构.md)；取得时间 2026-12-24。
- 本卡正文、Python 校验与回填脚本为项目自写，采用 MIT；适用条件：用于离线构建、审计 ATT&CK 覆盖矩阵与规则标签覆盖回填，layer 分数仅代表声明的统计口径，不代表真实环境检测有效性。证据状态：**文档核对**（字段约束与平台映射直接对照本地归档规范与源码；脚本正则与版本比较函数经本地内存运行自检，未在 Navigator 网页或生产 SIEM 中导入实测）。
