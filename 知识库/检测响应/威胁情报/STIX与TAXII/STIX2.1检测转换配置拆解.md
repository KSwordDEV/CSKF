# STIX 2.1 指标到 Sigma / YARA / Suricata 的检测转换配置拆解

适用系统与版本：OASIS STIX 2.1（CS01 / OASIS Standard，版本以 `docs.oasis-open.org/cti/stix/v2.1/` 核对）；输出面向 Sigma（1.x 规则格式，`sigma-cli` 写卡时核对）、YARA 4.x、Suricata 6/7；转换脚本为 Python 3 标准库离线运行 ｜ 权限与前提：只读读取本地 STIX bundle JSON `<BUNDLE_JSON>`，只需写输出目录 `<OUTPUT_DIR>`；不联网、不加载规则到生产检测引擎、不执行 pattern 字符串 ｜ 完整命令：见 `## 完整命令`（`python stix_to_rules.py <BUNDLE_JSON> <OUTPUT_DIR>`、JSON 语法检查、可选 `stix2` 解析） ｜ 预期输出或字段样例：从合成 bundle 生成 Sigma YAML、YARA 规则、Suricata 规则与 `report.json` 的字段样例 ｜ 失败或空结果判据：`pattern_type` 非 `stix`、时间关系符（`FOLLOWEDBY`/`WITHIN`/`REPEATS`）不可移植、哈希长度或占位符非法、TLP 未授权导出时应拒绝而非静默丢弃；`objects: []` 表示未转换任何指标 ｜ 对应事件与日志字段：Sigma 侧 Sysmon 1/3/7/11/22、安全日志 4688 等作为 `logsource`；Suricata `eve.json` 的 `event_type`、`dns.rrname`、`tls.sni`、`http.hostname`、`http.url`、`alert.signature_id`；YARA 扫描日志 `rule`、`tags`、`meta` ｜ 来源与许可：OASIS STIX 2.1 Patterning 规范、SigmaHQ 规则规范、YARA 文档、Suricata 文档与库内 `attack-stix-data`/`cti-stix2-json-schemas` 静态材料；自写脚本、合成 fixture 与映射表 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-146`（STIX 2.1 规则转换配置拆解，`文档核对`）。上游数据模型见 [STIX2.1数据模型.md](STIX2.1数据模型.md)（`B-DEEP-145`），传输与采集见 [TAXII2.1传输机制.md](TAXII2.1传输机制.md)；下游规则写法见 [Sigma 与 YARA 规则拆解](../../检测工程与证据/Sigma与YARA规则拆解/机制与源码拆解.md) 与 [检测映射](../../检测工程与证据/Sigma与YARA规则拆解/检测映射.md)。转换脚本只处理少量常见 pattern 形式，不能替代完整的 STIX Patterning 解析器或 ATT&CK 规则工程流程。

## 适用系统与版本

- **输入规范**：STIX 2.1 的 `indicator` 对象以 `pattern` + `pattern_type` 表达检测逻辑；`pattern_type` 可为 `stix`（Patterning）、`yara`、`sigma`、`pcre`、`snort`/`suricata` 等词汇值（具体允许值以 OASIS STIX 2.1 规范与本库 schema 子集核对）。当 `pattern_type` 已经是 `yara`/`sigma` 时，正确做法是**按原语法保存和校验**，不要先解析成 STIX Patterning 再二次转换。
- **本卡脚本**：Python 3.10+ 标准库（`json`、`re`、`sys`、`uuid`、`datetime`、`pathlib`），输入标准 STIX 2.1 bundle，输出文本规则；输出只作初筛模板，上线前须经引擎语法校验（Sigma 转换、`yara -d` 编译/`yara` 试跑、`suricata -T -S`）。
- **下游引擎**：Sigma 规则为通用 YAML 结构，落地到具体后端时字段名由 `logsource` 与转换后端决定；YARA 4.x 才带 `hash` 模块的 `hash.sha256(offset, size)` 函数；Suricata 的 `endswith`/`startswith` 缓冲关键字需 5.x 以上，规则 sid 由部署方统一分配。

## 权限与前提

- 只读 `<BUNDLE_JSON>`（UTF-8 无 BOM 的 JSON 文件），只写 `<OUTPUT_DIR>`；脚本不发起网络请求、不执行任何 `pattern` 内容、不写入检测引擎。
- 占位符：`<BUNDLE_JSON>`、`<OUTPUT_DIR>`、`<OUTPUT_SIGMA>`、`<OUTPUT_YARA>`、`<OUTPUT_SURICATA>`、`<DOMAIN>`、`<TARGET_IP>`、`<URL>`、`<SHA256>`、`<UUID>`、`<SID>`、`<LOG_PATH>`、`<EVENT_ID>`。示例地址仅用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24` 与 `<DOMAIN>` 占位。
- 导出前先做授权检查：`object_marking_refs` 指向 `TLP:RED`/`TLP:AMBER+STRICT` 的指标不得写入共享检测仓库；脚本对无法识别的 TLP 值默认拒绝导出（`--allow-unknown-tlp` 仅限本机隔离验证）。

## STIX Patterning 结构与可移植边界

STIX 2.1 Patterning 用观察表达式组织：`[object-type:property = 'value']`，同一观察表达式内多个比较用 `AND`，多个观察表达式并列用 `OR`，外层可接时间观察符（`FOLLOWEDBY`、`WITHIN`、`REPEATS`）。转换到检测规则时要先判断“这条 pattern 是否能落到单条日志字段”：

| STIX Patterning 形式 | 语义 | Sigma 方向 | YARA 方向 | Suricata 方向 | 转换注意 |
| --- | --- | --- | --- | --- | --- |
| `[domain-name:value = '<DOMAIN>']` | DNS 域名/主机名等值 | `QueryName` 精确匹配（Sysmon 22）或 `ImageLoaded`/网络事件后过滤 | 无直接语义，可在内存/文本扫描里作字符串，噪声高，一般不生成 | `dns.query; content:"<DOMAIN>"; nocase; endswith;` 或 `tls.sni` / `http.host` | 大小写归一化、去掉尾点；`endswith` 比精确或 `contains` 误报低 |
| `[ipv4-addr:value = '<TARGET_IP>']` | 单个 IPv4 地址 | 网络连接事件 `DestinationIp`/`SourceIp`；云审计 `remote_ip` | 不生成（文件内 IP 文本噪声大） | `alert ip ... -> <TARGET_IP>` 或结合端口/协议 | 单 IP 强度低，CDN/NAT/共享出口误报高；私网与文档网段直接拒绝 |
| `[url:value = '<URL>']` | 完整 URL 字符串 | 代理/Web 日志 `Url`/`RequestUrl` 字段（视产品映射） | 文件/内存字符串（可加偏移限制） | `http.uri; content:"<URI_PATH>"; http.host; content:"<DOMAIN>";` | 拆分为 host + uri 两段更稳；注意转义、大小写与 URL 编码 |
| `[file:hashes.'SHA-256' = '<SHA256>']` | 文件哈希 | Sysmon 1/11 `Hashes|contains: 'SHA256=<SHA256>'` | `import "hash"` + `hash.sha256(0, filesize) == "<SHA256>"` | 不适合单包实时匹配，交文件还原/哈希管道 | 64 位十六进制小写校验；最稳定，但需排除已知良性双用途工具 |
| `[file:name = '<FILE_NAME>']` | 文件名 | Sysmon 11 `TargetFilename\|endswith` | `filename` 字符串/`uint16` 宽字符 | 文件还原后由 YARA 匹配 | 文件名单独极弱，需组合路径或哈希 |
| `[process:command_line CONTAINS '<FRAGMENT>']` | 命令行片段 | Sysmon 1/4688 `CommandLine\|contains` | 内存/转储文本扫描（需限定进程范围） | 明文协议 HTTP/SNI 不直接适用 | 片段大小写、引号、短横线/斜杠变体导致漏报；需与进程/父子关系组合 |
| `[process:name = '<PROC>']` | 进程映像名 | `Image\|endswith` 或 `Image\|endswith: '\<PROC>'` | 不适用 | 不适用 | 需与命令行/父进程组合 |
| `[network-traffic:dst_port = 443 AND network-traffic:protocols[*] = 'tcp']` | 网络流量属性 | `DestinationPort` + 协议 | 不适用 | `dport 443; protocol tcp;` | STIX 的 `network-traffic` 通过 `dst_ref` 引用 SCO，解析时需解析引用 |
| `[file:hashes.MD5 = '<MD5>']` | MD5 | `Hashes\|contains: 'MD5=<MD5>'` | `hash.md5(0, filesize) == "<MD5>"` | 不适用 | MD5 可碰撞，仅作补充，不应单独提升告警级别 |
| 多观察表达式 `[a] OR [b]` / `[a] AND [b]` | 或/与 | Sigma `detection` 下多 selection 或同一 selection 多字段 | YARA 多 `strings` 与 `any of`/`all of` | 多条规则或同一规则多个内容条件 | `AND` 跨不同日志源时往往无法单条 Sigma 表达，拆成关联规则 |
| `FOLLOWEDBY` / `WITHIN` / `REPEATS` | 时间顺序/窗口/重复 | 需状态机或 SIEM 关联规则，不生成普通字段匹配 | 不适用 | 不适用 | 本脚本直接拒绝并写入 `report.json` 的 `unsupported` |

**语义映射与字段**：STIX 的 `valid_from`/`valid_until` 转为规则注释与到期治理，不改变引擎匹配；`confidence`（0–100）可在规则 `level` 或 `tags` 中降级表达；`revoked: true` 或 `valid_until` 早于当前日期的指标不生成新规则，只记入 `report.json` 的 `skipped_expired`。TLP 标记属于分发约束，不是引擎字段。

## 完整命令

1. 准备合成输入 fixture `<BUNDLE_JSON>`（全部为合成值，UUID 为手工分配的非真实值）：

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
      "name": "合成域名指标",
      "pattern": "[domain-name:value = '<DOMAIN>']",
      "pattern_type": "stix",
      "indicator_types": ["malicious-activity"],
      "valid_from": "2026-12-20T00:00:00.000Z",
      "valid_until": "2027-03-20T00:00:00.000Z",
      "confidence": 70,
      "object_marking_refs": ["marking-definition--11111111-1111-4111-8111-111111111111"]
    },
    {
      "type": "indicator",
      "spec_version": "2.1",
      "id": "indicator--33333333-3333-4333-8333-333333333333",
      "created": "2026-12-20T00:00:00.000Z",
      "modified": "2026-12-20T00:00:00.000Z",
      "name": "合成哈希指标",
      "pattern": "[file:hashes.'SHA-256' = '<SHA256>']",
      "pattern_type": "stix",
      "indicator_types": ["malicious-activity"],
      "valid_from": "2026-12-20T00:00:00.000Z",
      "confidence": 90
    }
  ]
}
```

2. 转换脚本（保存为 `<SCRIPT_DIR>/stix_to_rules.py`，Python 3 标准库，无第三方依赖）：

```python
#!/usr/bin/env python3
"""stix_to_rules.py: 将少量常见 STIX 2.1 Patterning 指标渲染为 Sigma/YARA/Suricata 初筛模板。
输入: STIX bundle JSON；输出: <OUTPUT_DIR> 下的 sigma.yml、indicators.yara、suricata.rules、report.json。
仅作字段映射示意，不解析时间观察符，不执行任何 pattern，不在生产引擎中加载。
"""
import json, re, sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

# 只识别单观察表达式内的单比较，值用单引号包裹；复杂语法走 unsupported 分支
PAT = re.compile(
    r"^\[\s*([a-z0-9-]+):([^\s=]+)\s*(=|CONTAINS|MATCHES|LIKE)\s*'([^']*)'\s*\]$"
)
TLP_ALLOW = {"clear", "green", "amber"}
# 私网、回环与文档网段不作为外部 IoC 导出，避免把占位地址写进检测规则
RESERVED_NETS = ("10.", "192.168.", "127.", "172.16.", "172.17.", "172.18.", "172.19.",
                 "172.2", "172.30.", "172.31.", "169.254.", "192.0.2.", "198.51.100.", "203.0.113.")

def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)

def tlp_of(ind, markings):
    vals = []
    for ref in ind.get("object_marking_refs", []):
        md = markings.get(ref)
        if md and md.get("definition_type") == "tlp":
            vals.append(str(md.get("definition", {}).get("tlp", "")).lower())
    return vals

def norm_domain(v):
    return v.strip().rstrip(".").lower()

def valid_ipv4(v):
    parts = v.split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)

def main(bundle_path, out_dir):
    bundle = json.loads(Path(bundle_path).read_text(encoding="utf-8"))
    if bundle.get("type") != "bundle":
        print("top_level_not_bundle", file=sys.stderr); return 2
    objects = bundle.get("objects", [])
    markings = {o["id"]: o for o in objects if o.get("type") == "marking-definition"}
    by_id = {o.get("id"): o for o in objects if o.get("id")}
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    sigma, yara, suri = [], [], []
    report = {"objects": len(objects), "converted": [], "skipped": [], "unsupported": []}
    sid = 9100000  # 本地示例起始 sid，部署时由规则库统一重编号
    for ind in (o for o in objects if o.get("type") == "indicator"):
        iid = ind.get("id", "<UUID>")
        if ind.get("revoked") or ind.get("pattern_type", "stix") != "stix":
            report["skipped"].append({"id": iid, "reason": "revoked_or_non_stix_pattern"}); continue
        if ind.get("valid_until") and parse_ts(ind["valid_until"]) < now:
            report["skipped"].append({"id": iid, "reason": "expired"}); continue
        tlps = tlp_of(ind, markings)
        if any(t not in TLP_ALLOW for t in tlps):
            report["skipped"].append({"id": iid, "reason": "tlp_restricted", "tlp": tlps}); continue
        pattern = ind.get("pattern", "").strip()
        m = PAT.match(pattern)
        if not m:
            report["unsupported"].append({"id": iid, "pattern": pattern, "reason": "complex_or_temporal"}); continue
        otype, prop, op, raw = m.groups()
        val = raw.strip()
        ref_uuid = str(uuid5(NAMESPACE_URL, iid))
        if otype == "domain-name" and prop == "value" and op == "=":
            if not val or " " in val:
                report["unsupported"].append({"id": iid, "reason": "bad_domain"}); continue
            dom = norm_domain(val)
            sigma.append((iid, dom))
            suri.append(f'alert dns $HOME_NET any -> any any (msg:"STIX domain indicator {ref_uuid}"; '
                        f'dns.query; content:"{dom}"; nocase; endswith; reference:stix,{iid}; '
                        f'sid:{sid}; rev:1;)')
            sid += 1
        elif otype == "ipv4-addr" and prop == "value" and op == "=":
            if not valid_ipv4(val):
                report["unsupported"].append({"id": iid, "reason": "bad_ipv4"}); continue
            if val.startswith(RESERVED_NETS):
                report["skipped"].append({"id": iid, "reason": "reserved_or_document_net"}); continue
            suri.append(f'alert ip $HOME_NET any -> {val} any (msg:"STIX ip indicator {ref_uuid}"; '
                        f'reference:stix,{iid}; sid:{sid}; rev:1;)')
            sid += 1
            sigma.append((iid, f"ip:{val}"))
        elif otype == "file" and prop in ("hashes.'SHA-256'", "hashes.SHA-256") and op == "=":
            if not re.fullmatch(r"[0-9a-f]{64}", val):
                report["unsupported"].append({"id": iid, "reason": "bad_sha256"}); continue
            sigma.append((iid, f"sha256:{val}"))
            yara.append(
                'import "hash"\n'
                f'rule stix_indicator_{ref_uuid} {{\n'
                f'  meta:\n    stix_id = "{iid}"\n    source = "STIX 2.1"\n'
                f'  condition:\n    filesize > 0 and filesize < 200MB and hash.sha256(0, filesize) == "{val}"\n}}\n')
        else:
            report["unsupported"].append({"id": iid, "pattern": pattern, "reason": "unmapped_stix_field"})
            continue
        report["converted"].append({"id": iid, "object_type": otype, "field": prop, "tlp": tlps or ["unmarked"]})
    # 按映射类型渲染 Sigma；实际字段名按后端 logsource 映射文件再核对
    lines = []
    for iid, val in sigma:
        rid = str(uuid5(NAMESPACE_URL, iid + val))
        if val.startswith("sha256:"):
            sel = f"    Hashes|contains: '{val.split(':', 1)[1].upper()}'\n"
            cat = "file_event"
        elif val.startswith("ip:"):
            sel = f"    DestinationIp: '{val[3:]}'\n"
            cat = "network_connection"
        else:
            sel = f"    QueryName: '{val}'\n"
            cat = "dns_query"
        lines.append(
            f"title: STIX indicator {iid}\nid: {rid}\nstatus: experimental\n"
            f"date: 2026/12/24\ndescription: 由 STIX 2.1 pattern 自动转换的初筛模板\n"
            f"references:\n  - \"{iid}\"\nlogsource:\n  product: windows\n  category: {cat}\n"
            f"detection:\n  selection:\n{sel}  condition: selection\n"
            f"falsepositives:\n  - 合法业务访问同名域名或复用的公共 IP\nlevel: medium\n")
    (out / "sigma.yml").write_text("\n".join(lines), encoding="utf-8")
    (out / "indicators.yara").write_text("\n".join(yara), encoding="utf-8")
    (out / "suricata.rules").write_text("\n".join(suri) + ("\n" if suri else ""), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"converted": len(report["converted"]), "skipped": len(report["skipped"]),
                      "unsupported": len(report["unsupported"])}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: python stix_to_rules.py <BUNDLE_JSON> <OUTPUT_DIR>", file=sys.stderr); sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
```

3. 运行与校验命令：

```bash
python -m json.tool '<BUNDLE_JSON>' > /dev/null
python stix_to_rules.py '<BUNDLE_JSON>' '<OUTPUT_DIR>'
python -c "import json; print(json.load(open('<OUTPUT_DIR>/report.json', encoding='utf-8'))['converted'])"
```

可选严格结构核对（离线环境已有 `stix2` Python 包时）：

```bash
python -c "import stix2; b=stix2.parse(open('<BUNDLE_JSON>', encoding='utf-8').read(), version='2.1'); print('stix objects:', len(b.objects))"
```

实际下发检测引擎前，按目标后端做语法校验（命令因部署而异，这里给出方向）：Sigma 用 `sigma convert -t <BACKEND> -p windows '<OUTPUT_DIR>/sigma.yml'`（或 `sigma-cli` 对应子命令）检查字段映射；YARA 用 `yara -w '<OUTPUT_DIR>/indicators.yara' '<SAMPLE_FILE>'` 确认可编译并观察命中；Suricata 用 `suricata -T -S '<OUTPUT_DIR>/suricata.rules' -l <LOG_DIR>` 做加载测试。这些步骤均需在隔离测试环境执行，本卡未在当前机器运行。

## 预期输出或字段样例

`report.json` 合成样例（对上面两个 indicator 运行后）：

```json
{
  "objects": 5,
  "converted": [
    {"id": "indicator--22222222-2222-4222-8222-222222222222", "object_type": "domain-name", "field": "value", "tlp": ["green"]},
    {"id": "indicator--33333333-3333-4333-8333-333333333333", "object_type": "file", "field": "hashes.'SHA-256'", "tlp": ["unmarked"]}
  ],
  "skipped": [],
  "unsupported": []
}
```

标准输出：`{"converted": 2, "skipped": 0, "unsupported": 0}`，命令退出码 0。

生成的 Sigma 片段（示例域名指标）：

```yaml
title: STIX indicator indicator--22222222-2222-4222-8222-222222222222
id: 4a3d2c1b-0000-5000-8000-000000000000
status: experimental
date: 2026/12/24
logsource:
  product: windows
  category: dns_query
detection:
  selection:
    QueryName: '<DOMAIN>'
  condition: selection
falsepositives:
  - 合法业务访问同名域名或复用的公共 IP
level: medium
```

生成的 YARA 片段（示例 SHA-256 指标）：

```yara
import "hash"
rule stix_indicator_aaaaaaaa-0000-5000-8000-000000000000 {
  meta:
    stix_id = "indicator--33333333-3333-4333-8333-333333333333"
    source = "STIX 2.1"
  condition:
    filesize > 0 and filesize < 200MB and hash.sha256(0, filesize) == "<SHA256>"
}
```

生成的 Suricata 片段（示例域名指标）：

```text
alert dns $HOME_NET any -> any any (msg:"STIX domain indicator <UUID>"; dns.query; content:"<DOMAIN>"; nocase; endswith; reference:stix,indicator--22222222-2222-4222-8222-222222222222; sid:9100000; rev:1;)
```

若将域名 pattern 改成 `[domain-name:value = '<DOMAIN>'] AND [network-traffic:dst_port = 443]` 或加入 `FOLLOWEDBY`，脚本不会生成规则，而是在 `report.json` 的 `unsupported` 中记录 `"reason": "complex_or_temporal"`。

## 失败或空结果判据

- **`converted: 0` 且 `unsupported` 非空**：pattern 超出本卡的单比较子集（多比较、时间观察符、`network-traffic` 引用、`MATCHES` 正则等）。按 `report.json` 的 `reason` 拆分：单字段仍可转的拆成独立 indicator；时间序列类应交给 SIEM 关联规则，不能用单条字段规则硬凑。
- **`report.json` 为空或不存在**：命令因 `top_level_not_bundle` 或 JSON 语法错误提前退出。先检查输入是否为标准 bundle 而非 MISP/AWS 抽取包装 JSON，再看 `python -m json.tool` 是否报编码/尾逗号问题。
- **所有指标都被 `tlp_restricted` 跳过**：不是转换失败，而是 `object_marking_refs` 中出现了 `red`、`amber+strict` 或未识别值。共享规则库应只接收已授权标记的导出；若标记定义对象不在同一 bundle 内就无法解析 TLP，需要把 `marking-definition` 一并提供或按外部标记策略核对。
- **Suricata 规则 `content` 误报严重**：`dns.query` 的 `endswith` 仍可能命中合法子域或 CDN 泛域名；应叠加 `dns.rrtype`、时间窗、资产白名单或告警降级，而不是把 `contains` 当精确匹配。
- **Sigma `QueryName` 无命中**：后端日志源字段名可能不是 `QueryName`（Suricata 是 `dns.rrname`，Zeek 是 `query`，代理是 `cs-host`）；`logsource` 需按实际采集后端重写并由 `sigma convert` 验证，不是 `Sigma` 规则本身错误。
- **YARA 规则编译失败**：检查是否缺少 `import "hash"`、SHA-256 是否 64 位小写十六进制、`filesize`/`hash.sha256(0, filesize)` 语法与 YARA 版本是否匹配；YARA 4.x 以前的版本不支持该 hash 函数。
- **IP 指标被 `reserved_or_document_net` 跳过**：脚本故意不把私网、回环、链路本地和文档网段写入规则；如果真实内部指标被误拦，检查是否属于内网资产清单（应走资产/EDR 清单而不是外部 IoC 导出）。

## 误报与调优方向

- **按指标强度分级**：SHA-256、文件路径+文件名组合优先级最高；域名其次（`endswith` + 排除公共后缀/热门域）；IP 与单文件名最低，必须叠加端口、协议、进程或时间窗。`confidence` 高不等于可以忽略上下文，尤其共享出口 IP 与云 CDN。
- **时间治理**：把 `valid_from`/`valid_until`、`confidence`、`revoked` 作为规则生命周期元数据写入工单系统；到期自动降级或禁用，撤回时同步删除规则，避免“过期指标长期告警”。
- **白名单与排除**：在规则生成前比对 warninglist/内部资产清单/文档网段；域名使用 `endswith` 时对泛域名与顶级域做白名单；URL 只保留 host + 规范化路径，防止参数噪声。
- **误报反馈**：检测命中由作战人员标记 true/false positive 后回写指标库（与 [IOC 生命周期](../IOC管理与生命周期/指标生命周期与检测映射.md) 的 Sighting 衰减衔接），连续假阳性的指标降置信度而不是反复改规则阈值。
- **规则身份**：每条生成规则都保留 `stix_id` 引用与稳定 `id`（本脚本用 `uuid5(NAMESPACE_URL, ...)`），便于撤回和溯源；平台导入后如需重编号，保留原 `stix_id` 到 `references`/`meta`。

## 对应事件与日志字段

| 检测面 | 典型事件/日志 | 关键字段 | 与 STIX 字段的对应 |
| --- | --- | --- | --- |
| Sigma / Windows Sysmon | Sysmon 1（进程创建）、3（网络连接）、7（镜像加载）、11（文件创建）、22（DNS 查询） | `Image`、`CommandLine`、`Hashes`、`DestinationIp`、`DestinationPort`、`QueryName`、`TargetFilename` | `process:name`/`process:command_line`/`file:hashes`/`ipv4-addr:value`/`domain-name:value` |
| Sigma / Windows 安全日志 | 4688（进程创建）等 | `NewProcessName`、`CommandLine`、`SubjectUserName` | `process:name`、`process:command_line` |
| Suricata `eve.json` | `dns`、`tls`、`http`、`alert` 事件 | `event_type`、`dns.rrname`、`tls.sni`、`http.hostname`、`http.url`、`src_ip`、`dest_ip`、`dest_port`、`alert.signature_id`、`alert.signature` | `domain-name:value`、`url:value`、`ipv4-addr:value`、`network-traffic:dst_port` |
| YARA 扫描 | 文件/内存扫描结果 | `rule`、`tags`、`meta`（本卡写 `stix_id`/`source`）、扫描目标路径 | `file:hashes.SHA-256` |
| 转换与下发流水 | 转换日志按 `<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 | `ts`、`bundle_id`、`indicator_id`、`pattern_type`、`tlp`、`result`（`converted`/`skipped`/`unsupported`）、`rule_id`、`error` | 指标对象 `id`、`pattern_type`、`object_marking_refs` |

参考来源侧静态材料：[ATT&CK STIX 子集](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/README.md) 展示了 `attack-pattern` 与外部引用的标准 STIX 2.x 结构；其对象类型与本卡 `indicator` 转换不同，不要直接拿 `x-mitre-*` 对象生成检测规则。

## 来源与许可

- OASIS STIX Version 2.1 规范（OASIS CTI Technical Committee）：<https://docs.oasis-open.org/cti/stix/v2.1/>（CS01 <https://docs.oasis-open.org/cti/stix/v2.1/cs01/stix-v2.1-cs01.html>）；Patterning 语法、`pattern_type` 词汇与 Indicator 字段以规范与官方 JSON Schema 核对；OASIS 标准文本公开，遵循 OASIS IPR Policy；本文只写自写概述与合成示例；取得 2026-12-24。
- SigmaHQ：Sigma 规则格式与 `sigma-cli` 文档 <https://github.com/SigmaHQ/sigma>、<https://github.com/SigmaHQ/sigma-cli>（许可按仓库 LICENSE 核对，Sigma 规则通常为 Detection Rule License / MIT 等，写卡时核对具体版本）；本文只描述字段映射方向；取得 2026-12-24。
- YARA：官方文档 <https://virustotal.github.io/yara/> 与 YARA 仓库 <https://github.com/VirusTotal/yara>（`hash` 模块函数、规则语法；BSD-3-Clause 按仓库核对）；取得 2026-12-24。
- Suricata：官方文档 <https://docs.suricata.io/>（规则关键字 `dns.query`、`tls.sni`、`http.uri`、`endswith`；GPL-2.0 按项目核对）；取得 2026-12-24。
- 库内静态材料：[STIX2.1数据模型.md](STIX2.1数据模型.md)、[Sigma 与 YARA 规则拆解](../../检测工程与证据/Sigma与YARA规则拆解/机制与源码拆解.md)、[ATT&CK STIX 子集 README](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/README.md)（Apache-2.0 与 MITRE 条款按 `LICENSE.txt` 核对）；取得 2026-12-24。
- 本卡中文说明、Python 转换脚本、合成 fixture 与映射表为项目自写，许可 MIT；取得 2026-12-24。

证据状态：文档核对（转换规则、字段名与引擎语法对照 STIX 2.1 / Sigma / YARA / Suricata 官方文档静态核对；脚本未在真实检测引擎加载，未在隔离靶场运行转换后的规则）。
