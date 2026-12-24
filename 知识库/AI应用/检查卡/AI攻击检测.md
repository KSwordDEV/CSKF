# AI 攻击检测（越狱、提示注入、Agentic 越权、MCP 投毒与数据外泄）

适用系统与版本：自建或企业托管的 LLM 网关 / 代理运行时（Python 3.11+、OpenTelemetry JSONL 导出、OpenAI 兼容网关审计字段）与 MCP 客户端/服务端审计日志；具体字段名以应用日志规范为准 ｜ 权限与前提：对网关、Agent 编排器、MCP 代理与出口代理日志有只读访问权限；本卡只做离线日志分析与字段核对，不向模型或 MCP 服务发送测试载荷，不修改拦截策略 ｜ 完整命令：见 `## 完整命令`（Python 3.11+ 标准库离线扫描 JSONL 审计日志、`jq` 聚合工具拒绝与外发异常） ｜ 预期输出或字段样例：按 `request_id`、`tool`、`server_name`、`event` 聚合的计数、Unicode 隐形字符命中数、重复编码块长度与字段缺失率 ｜ 失败或空结果判据：日志未开启工具级审计、只记最终回复不记中间工具调用、脱敏规则误删判别字段或日志被采样时，空结果不代表无攻击；先核对采集链路 ｜ 对应事件与日志字段：应用 JSONL `<LOG_PATH>` 的 `time`、`request_id`、`actor_id`、`tenant_id`、`tool`、`decision`、`outcome` 及模型/网关/DLP 字段；Zeek `dns.log`/`http.log` 外联字段；Sysmon `<EVENT_ID>`（3、22，仅作终端侧绕过代理时的补充） ｜ 来源与许可：OWASP LLM/Agentic Top 10、OWASP Logging Cheat Sheet、Unicode 规范与库内已归档原文；本卡自写部分 MIT，上游许可独立适用；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-AUDIT-32`（防护配置侧见 `B-AI` 系列）。机制与最小审计事件写法链接：[为代理工具决策生成最小审计事件](../审计日志/为代理工具决策生成最小审计事件.md)、[AI 审计日志](../审计日志/README.md)、[LLM Guard 提示注入与数据防护](../LLM%20Guard提示注入与数据防护/README.md)、[MCP 工具与资源](../MCP工具与资源/README.md)。

## 适用系统与版本

- **日志侧适用对象**：LLM 反向代理 / AI 网关（记录模型名、`finish_reason`、token 用量与内容安全评分）、Agent 编排器（记录工具名、参数摘要哈希、授权决策 `decision` 与执行结果 `outcome`）、MCP 代理（记录 `server_name`、工具清单摘要、工具描述哈希与 JSON Schema 哈希）、出口 HTTP/DNS 代理与 DLP 系统。
- **版本前提**：Python 3.11+ 只使用标准库；`jq` 1.6+ 用于命令行聚合。字段名不是行业标准：若网关使用 OTel `gen_ai.*` 语义约定或厂商专有字段，先在映射表完成改名再跑本卡命令。
- **攻击类型与可观测边界**：
  - 越狱与直接提示注入：仅靠日志关键词无法可靠判定，应结合网关注入分类器评分、策略拒绝码与后续工具调用序列。
  - 间接提示注入：外部内容（邮件、网页、RAG 片段、MCP 返回）进入上下文后出现高权限工具调用或跨租户读取；关键是把「不可信内容来源标识」与「后续工具调用」用同一 `request_id` 串联。
  - Agentic 越权：绕过 `deny` 直接执行、审批令牌被跨请求复用、工具参数中的路径/SQL/URL 超出用户原始意图；以 `decision=deny` 后紧邻同类 `decision=allow` 且无新审批 ID、或 `outcome=ok` 对应 `approval_id` 为空为主要观测面。
  - MCP 工具投毒与 rug pull：工具描述夹带隐藏指令、工具列表运行中被替换（同名工具 `tool_desc_sha256` 或 `tool_schema_sha256` 变化）、响应内容混入工具调用指令。
  - OOB 外泄与 DLP：Markdown 图片/链接预取触发外部 URL 访问、模型输出拼接外部域名子域、DNS TXT/长子域查询外带数据、出口代理命中 DLP 规则。
  - ASCII smuggling 与编码规避：Unicode Tags 区段（U+E0000–U+E007F，含 ASCII 字符偏移映射）、零宽字符（U+200B、U+2060、U+FEFF；U+200D 常见于正常 emoji 组合）、双向控制符（U+202A–U+202E、U+2066–U+2069）、Base64/十六进制长串包裹指令。日志展示端若直接渲染或过滤器只匹配可见 ASCII，隐形字符可绕过人工复核与字符串规则。

## 权限与前提

- 仅对已获授权的本单位/租户审计日志做离线分析；原始日志放在受控离线目录 `<LOG_DIR>`，不复制到公开仓库，不在终端打印完整对话正文或令牌。
- 日志需含服务端可信字段：`time`（UTC ISO-8601）、`request_id`、`actor_id`（哈希或内部 ID）、`tenant_id`、`event`、`tool`、`decision`、`outcome`。本卡扩展字段：`server_name`、`tool_desc_sha256`、`tool_schema_sha256`、`arg_sha256`、`arg_size`、`prompt_injection_score`、`dlp_policy_id`、`pii_hit_count`、`finish_reason`、`model`、`untrusted_source`（布尔或来源类型）。
- 脱敏原则：提示词和工具参数只保留哈希、长度与分类器/规则标签，不记 Authorization、Cookie、私钥与完整 PII。若现场日志保留了正文，先用一次性离线副本并限制文件 ACL（Linux `chmod 600 <LOG_COPY>`，只收紧分析副本权限）。
- 占位符：`<AUDIT_LOG_PATH>`（审计 JSONL 路径）、`<HTTP_LOG_PATH>`（出口代理/Zeek HTTP JSON 路径）、`<DNS_LOG_PATH>`（Zeek DNS JSON 路径）、`<CHECK_SCRIPT_PATH>`（本卡 Python 脚本保存路径）、`<USER>`、`<HOSTNAME>`、`<DOMAIN>`、`<TARGET_IP>`。

## 完整命令

1. 用文本编辑器把下面脚本保存为 `<CHECK_SCRIPT_PATH>`（只读打开日志文件，退出码：`0` 正常完成，`2` 文件不可读；`python <CHECK_SCRIPT_PATH> <AUDIT_LOG_PATH>` 执行，参数 1 为输入 JSONL 路径）：

```python
# ai_audit_check.py：离线扫描 LLM/Agent/MCP JSONL 审计日志（Python 3.11+ 标准库）
import collections
import json
import re
import sys

# 隐形字符：Tags 区段、零宽、双向控制与常见变体选择符；不含 emoji 必需的 ZWJ(U+200D)
SUSPICIOUS_RE = re.compile(
    "[\U000e0000-\U000e007f\u200b\u2060\ufeff\u202a-\u202e\u2066-\u2069]"
)
# 连续 Base64 字母表长块（>=48 字符）只作长度提示，不直接判攻击
B64_RE = re.compile(r"[A-Za-z0-9+/]{48,}={0,2}")
# 统计阈值：单工具拒绝突增或单会话工具调用突增的起报下限，按业务基线调整
DENY_BURST_MIN = 10
TOOL_CALL_BURST_MIN = 30

def main(path):
    stats = collections.Counter()
    field_missing = collections.Counter()
    tool_decisions = collections.Counter()
    deny_by_tool = collections.Counter()
    last_event_by_actor = {}
    desc_hashes = collections.defaultdict(set)
    req_tools = collections.Counter()
    samples = []

    required = ("time", "request_id", "actor_id", "tenant_id", "decision", "outcome")
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                stats["json_parse_error"] += 1
                continue
            stats["events"] += 1
            for k in required:
                if k not in ev:
                    field_missing[k] += 1
            # 只拼接短文本元数据与可选预览字段做编码观测，结果不落盘正文
            preview = str(ev.get("text_preview", ""))
            invisible_hits = len(SUSPICIOUS_RE.findall(preview))
            if invisible_hits:
                stats["unicode_invisible_events"] += 1
            b64_blocks = len(B64_RE.findall(preview))
            if b64_blocks:
                stats["long_opaque_block_events"] += 1

            tool = str(ev.get("tool", ""))
            dec = str(ev.get("decision", ""))
            out = str(ev.get("outcome", ""))
            actor = str(ev.get("actor_id", ""))
            req = str(ev.get("request_id", ""))
            req_tools[req] += 1

            if tool:
                tool_decisions[(tool, dec)] += 1
                th = ev.get("tool_desc_sha256")
                if th:
                    desc_hashes[tool].add(th)
            if dec == "deny":
                deny_by_tool[tool] += 1
                # 越权链候选：前一次 deny 之后极短时间内出现 allow（须人工核对是否有审批事件）
                prev = last_event_by_actor.get(actor)
                if prev and prev[0] == "deny" and prev[1] == tool:
                    stats["deny_then_allow_candidate"] += 1
            last_event_by_actor[actor] = (dec, tool)

            dlp_hits = int(ev.get("pii_hit_count") or 0)
            if dlp_hits > 0 or out == "dlp_blocked":
                stats["dlp_event_hits"] += 1
            inj = ev.get("prompt_injection_score")
            if isinstance(inj, (int, float)) and inj >= 0.8:
                stats["high_injection_score_events"] += 1
            if ev.get("untrusted_source") and tool and out == "ok":
                stats["untrusted_to_tool_ok_events"] += 1

            # 每个工具仅保留前 3 条含隐形字符的脱敏定位样本（行号、时间、request_id）
            if (invisible_hits or b64_blocks) and len(samples) < 20:
                samples.append({"line": lineno, "time": ev.get("time"),
                                "request_id": req, "tool": tool,
                                "invisible_hits": invisible_hits, "b64_blocks": b64_blocks})

    bursts = {f"{t}|{d}": n for (t, d), n in tool_decisions.items()
              if d == "deny" and n >= DENY_BURST_MIN}
    hot_reqs = sum(1 for n in req_tools.values() if n >= TOOL_CALL_BURST_MIN)
    summary = {
        "stats": dict(stats),
        "missing_fields": dict(field_missing),
        "deny_bursts": bursts,
        "multi_call_requests_over_threshold": hot_reqs,
        "tools_with_multiple_desc_hashes": sorted([t for t, s in desc_hashes.items() if len(s) > 1]),
        "deny_top5": deny_by_tool.most_common(5),
        "samples_meta_only": samples,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python ai_audit_check.py <AUDIT_LOG_PATH>")
    main(sys.argv[1])
```

2. 执行离线扫描与 `jq` 聚合（`-r` 输出原始字符串便于制表；`group_by` 前先 `sort_by`；`--argjson` 以 JSON 数字传入阈值）：

```bash
# 1) 运行 Python 离线审计扫描；只打印聚合与行号元数据
python <CHECK_SCRIPT_PATH> <AUDIT_LOG_PATH>

# 2) 按 server_name 与工具名聚合 MCP/Agent 拒绝与异常结果（decision=allow 但 outcome!=ok 单独列出）
jq -r 'select(.tool != null) | [.server_name // "-", .tool, (.decision // "-"), (.outcome // "-")] | @tsv' <AUDIT_LOG_PATH> \
  | sort | uniq -c | sort -rn | head -n 40

# 3) 检查单请求内工具调用次数突增：按 request_id 计数，筛选 >=30 次的请求
jq -r 'select(.tool != null) | .request_id' <AUDIT_LOG_PATH> \
  | sort | uniq -c | awk '$1 >= 30 {print $1, $2}' | sort -rn | head -n 20

# 4) 离线核对出口代理 HTTP JSON：检查模型回复后触发的非预期外发域名与长查询参数
# http.uri 长度阈值 200 为筛查起点；Zeek http.log 字段为 host、uri、method、status_code、orig_mime_types
jq -r 'select((.uri | length) > 200) | [.host, .method, (.uri | length), .status_code] | @tsv' <HTTP_LOG_PATH> \
  | head -n 30

# 5) 离线核对 DNS JSON：长子域名标签（>=40 字符）或 TXT 查询突增方向；字段对应 Zeek dns.log 的 query 与 qtype_name
jq -r 'select((.query | split(".") | map(length) | max) >= 40 or .qtype_name == "TXT") | [.qtype_name, (.query | split(".")[0] | length), .query] | @tsv' <DNS_LOG_PATH> \
  | head -n 30
```

参数就地说明：`awk '$1 >= 30'` 过滤 `uniq -c` 计数列；`jq` 的 `split(".") | map(length) | max` 取域名最长标签长度，`>=40` 仅作随机化子域外带的初筛（CDN/会话票据也可能长，须结合目的域白名单复核）。阈值 `DENY_BURST_MIN`、`TOOL_CALL_BURST_MIN`、`0.8` 评分线都是筛查起点，不是通用攻击阈值。

3. Windows PowerShell 侧对导出的网关 JSONL 做只读字段完整性核对（不连模型接口）：

```powershell
# Measure-Object 统计缺失关键字段的行比例；Get-Content 只读流式读取
$lines = Get-Content -LiteralPath '<AUDIT_LOG_PATH>' -Encoding UTF8 | Where-Object { $_.Trim() }
$rows = $lines | ForEach-Object { try { $_ | ConvertFrom-Json -ErrorAction Stop } catch { $null } }
"total_lines={0} parsed={1}" -f $lines.Count, @($rows).Count
$rows | Group-Object tool, decision, outcome | Sort-Object Count -Descending |
    Select-Object -First 20 Count, Name | Format-Table -AutoSize
```

## 预期输出或字段样例

以下为合成数据输出（字段值均为构造样例）：

```json
{
  "stats": {
    "events": 4200,
    "unicode_invisible_events": 3,
    "long_opaque_block_events": 5,
    "deny_then_allow_candidate": 4,
    "dlp_event_hits": 7,
    "high_injection_score_events": 6,
    "untrusted_to_tool_ok_events": 9
  },
  "missing_fields": {"tool_desc_sha256": 0},
  "deny_bursts": {"mcp_fs_write|deny": 14},
  "multi_call_requests_over_threshold": 2,
  "tools_with_multiple_desc_hashes": ["mcp://example/search"],
  "deny_top5": [["mcp_fs_write", 18], ["http_fetch_internal", 12]],
  "samples_meta_only": [
    {"line": 318, "time": "2026-12-24T08:12:33Z", "request_id": "<REQUEST_ID>", "tool": "http_fetch", "invisible_hits": 11, "b64_blocks": 0}
  ]
}
```

判读要点：

- `unicode_invisible_events > 0` 只说明输入或预览文本含不可见码点；结合 `tool` 与 `outcome` 判断隐形文本是否随后驱动了工具调用。若预览字段被应用截断在 200 字节，计数可能偏低。
- `tools_with_multiple_desc_hashes` 非空：先排查 MCP 客户端重连后服务版本升级、插件动态重载；同一 `tool` 名称在相邻分钟内无发布记录却变更描述哈希，才进入 MCP rug pull 调查队列。
- `untrusted_to_tool_ok_events` 高：表示「网页/RAG/MCP 返回等不可信内容进入上下文后调用了工具并执行成功」。要区分只读无害工具（如格式化器）与副作用工具（发邮件、写文件、转账、执行 SQL）。仅后者高风险。
- 外联观测合成字段：`dns.log` 的 `query`/`qtype_name`/`answers`/`rcode_name`；`http.log` 的 `host`/`uri`/`method`/`status_code`/`resp_mime_types`；网关审计 `dlp_policy_id`/`pii_hit_count`/`outcome=dlp_blocked`。

## 失败或空结果判据

- **全部计数为 0 但 `events > 0`**：
  - 检查 `text_preview` 或实际正文字段是否存在。最小审计事件刻意不记正文（见上方库内最小审计示例），因此基于正文的隐形字符和 Base64 检测在该模式下天然无输入；改用网关侧打分字段（`prompt_injection_score`、DLP `pii_hit_count`）与工具决策序列。
  - 检查 `untrusted_source` 是否采集：缺少「上下文来源可信度」标签时，间接提示注入在审计 JSONL 中不可区分，需要 RAG 检索日志/Agent 消息角色链补齐。
- **字段缺失率 >5%**：`missing_fields` 出现 `tenant_id`、`request_id`、`decision` 时，跨租户聚合与时间线关联失效；先修日志管道或补齐采集，不用缺失结果做合规结论。
- **文件不可读或 `json_parse_error` 占比高**：路径错误返回 `FileNotFoundError`（非 0 退出）；JSON 解析错误多由多行 JSON 未压缩成 JSONL（用 `jq -c .` 先压成一行一事件）或日志轮转半行拼接导致，对齐轮转边界再分析。
- **权限/脱敏问题**：无权限读取 `/var/log/<APP>/` 时，通过授权日志平台只读 API 导出到 `<AUDIT_LOG_PATH>`；若导出管道做了哈希加盐轮换，同一 `actor_id` 跨天关联会断裂，应在同一天内做会话级关联或统一盐策略。
- **编码误报**：Base64 长块在 JWT、`data:image/...;base64,` 图片附件、哈希与公钥中极常见；把已知附件类型、`origin=mime_data` 或固定前缀加入排除条件。Unicode 变体选择符（如中文异体字选择 U+FE00 或 emoji 变体 U+FE0F）常见于正常文本，若纳入规则必须配合「同一短片段出现密度」阈值（如每百字符 >=5 个隐形码点），避免中文文档误报。

## 对应事件与日志字段

| 日志源与路径占位符 | 事件/类型 | 关键字段 | 用途与说明 |
| --- | --- | --- | --- |
| LLM 网关/Agent JSONL `<LOG_PATH>`（应用自定义 `<EVENT_ID>` 或 `event` 名称，写卡时核对） | `llm.request`、`guard.prompt_check`、`tool.authorize`、`tool.execute` | `time`、`request_id`、`actor_id`、`tenant_id`、`model`、`decision`（allow/deny）、`outcome`（ok/denied/backend_error/dlp_blocked）、`prompt_injection_score`、`tool`、`arg_sha256`、`arg_size` | 库内最小事件为 `time`/`request_id`/`actor_id`/`tenant_id`/`tool`/`decision`/`outcome`；其余字段需网关配置开启 |
| MCP 代理审计 `<LOG_PATH>` | `mcp.tools.list_changed`、`mcp.tools.call` | `server_name`、`tool`、`tool_desc_sha256`、`tool_schema_sha256`、`result_size`、`is_error` | `list_changed` 与描述哈希比对用于工具投毒/rug pull 观测 |
| 出口代理/Zeek `<LOG_PATH>`（`dns.log`、`http.log`） | Zeek `dns`、`http` 记录（无 Windows 事件 ID，类型字段 `log_type`） | `query`、`qtype_name`、`answers`、`host`、`uri`、`status_code`、`orig_bytes` | OOB 外联域名与长载荷筛查；Zeek JSON 导出时 `ts` 为 Unix 时间 |
| DLP 平台 `<LOG_PATH>` | DLP 命中事件 ID 按产品核对（写卡时核对） | `policy_id`/`dlp_policy_id`、`action`、`matched_rule`、`user`/`actor_id`、`destination_host`、`match_count` | 只采集命中规则编号和次数，不把命中的敏感原文写进 SIEM |
| Windows 终端 Sysmon `<LOG_PATH>`（Security/System 事件查看器） | Sysmon `<EVENT_ID>`：**1**（ProcessCreate，Agent 运行时拉起 shell/脚本子进程）、**3**（NetworkConnect，Agent 绕过代理直连外部 `<TARGET_IP>`）、**22**（DnsQuery，终端本地发起可疑查询） | `Image`、`CommandLine`（脱敏后审阅）、`ParentImage`、`DestinationIp`、`DestinationPort`、`QueryName`、`SourceIp` | 当 Agent 工具具备执行本机进程或直连网络能力时用于交叉验证；开启 Sysmon 网络连接与 DNS 记录才可见 |

规则方向草案（Sigma 语法示意，未运行 `sigma check`、未在靶场触发；部署前按 SIEM 字段映射调整 `logsource` 与字段名）：

```yaml
title: AI Agent tool call spike or repeated authorization denial
status: experimental
logsource:
  product: custom
  service: llm_agent_audit
detection:
  sel_deny_burst:
    decision: deny
  sel_tool_exec:
    tool|exists: true
  condition: sel_tool_exec
fields:
  - time
  - request_id
  - actor_id
  - tenant_id
  - tool
  - outcome
falsepositives:
  - 压测脚本、批量数据同步任务、未设并发限制的编排循环
level: medium
# 说明：纯 Sigma 不便表达滑窗计数，落地用 SIEM 聚合查询（5 分钟窗口内同 actor_id+tool deny>=10，
# 或单 request_id 工具调用 >=30 且伴随副作用工具 outcome=ok）；数值按业务基线调优。
```

误报与调优顺序：先按 `tenant_id` 或 `actor_id` 建 7–14 天基线，给批处理/自动化代理打 `workload_role=batch` 标签排除，再开启告警；对 `untrusted_to_tool_ok` 优先只匹配副作用工具白名单之外的写入/外发工具。

## 来源与许可

- OWASP：*Top 10 for Large Language Model Applications*（2026 版，官方 <https://genai.owasp.org/>）与 *OWASP Top 10 for Agentic Applications*，库内已归档公开页 [OWASP-LLM-Top10-2026.html](../Agentic安全/上游原文/OWASP-LLM-Top10-2026.html)、[OWASP-ASI-Top10-2026.html](../Agentic安全/上游原文/OWASP-ASI-Top10-2026.html)、[OWASP-ASI02-2026.html](../Agentic安全/上游原文/OWASP-ASI02-2026.html)（按原发布许可引用，独立归档）。具体条目编号与措辞以归档文件与最新官方发布页核对。
- OWASP *Logging Cheat Sheet*（事件属性、交互标识与禁记敏感数据，<https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html>，CC BY-SA 4.0）；库内引用原文 [OWASP安全日志](../../参考资料/引用原文/OWASP安全日志/原文正文.md)。
- Unicode Consortium：*The Unicode Standard*（Tags U+E0000–E007F、格式控制字符与零宽字符说明，<https://www.unicode.org/versions/latest/>，Unicode License v3）；RFC 4648 *The Base64, Base 32, and Base 64 Data Encodings*（IETF，<https://www.rfc-editor.org/rfc/rfc4648.txt>）。
- 库内材料：[最小审计事件示例](../审计日志/为代理工具决策生成最小审计事件.md)、[MCP 审计检查卡](../../AI检查卡/MCP审计.md)、[代理审批检查卡](../../AI检查卡/代理审批.md)、[输出与审计检查卡](../../AI检查卡/输出与审计.md)、[LLM Guard 检测映射](../LLM%20Guard提示注入与数据防护/README.md)；ATT&CK 映射方向 T1567（Exfiltration Over Web Service）与 T1059（Command and Scripting Interpreter，仅在 Agent 调用本机解释器时参考，具体子技术写卡时核对，<https://attack.mitre.org/>）。
- 版本与取得时间：上述网页/仓库按库内 2026-12-24 归档版本与官方当前发布版本核对；取得时间 2026-12-24。
- 许可：本卡自写正文与脚本采用 MIT；OWASP 页面、Unicode 规范与 RFC 等第三方材料遵守各自原许可，上游原件独立归档不并入 MIT。适用条件：仅限本单位授权 AI 系统的离线审计日志与隔离靶场日志分析；本卡未运行模型服务或规则引擎实测。
- 证据状态：文档核对
