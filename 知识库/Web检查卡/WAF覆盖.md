# WAF 规则与覆盖检查

适用系统与版本：ModSecurity v2.9/v3（libmodsecurity）与 OWASP CRS 3.3/4.x、云 WAF 或商业 WAF；反向代理 Nginx 1.18–1.28/Apache 2.4；检查工具 `curl` 7.x–8.x、`grep`、`jq`、`python3` 3.8+ ｜ 权限与前提：读取 WAF 配置/审计日志需授权；动态覆盖测试仅对授权站点发送无害分类探针，低频率，不进行真实利用或资源耗尽测试 ｜ 完整命令：见「完整命令」 ｜ 预期输出或字段样例：见「预期输出或字段样例」 ｜ 失败或空结果判据：见「失败或空结果判据」 ｜ 对应事件与日志字段：WAF 审计/拦截日志（`transaction_id`、`rule_id`、`message`、`severity`、`action`、`uri`、`client_ip`、`status`）、Web 访问日志、WAF 引擎错误日志 ｜ 来源与许可：见「来源与许可」 ｜ 证据状态：文档核对

## 适用系统与版本

- WAF 引擎：ModSecurity v2.9.x（Apache 模块）/ v3.x（libmodsecurity，Nginx 连接器）、OWASP Coraza（兼容部分 CRS）、云/CDN WAF（规则以厂商为准）、商业 WAF。
- 规则集：OWASP Core Rule Set（CRS）3.3.x 与 4.x，常见规则范围：`920xxx` 协议/编码、`930xxx` LFI、`931xxx` RFI、`932xxx` RCE、`933xxx` PHP、`934xxx` 通用、`941xxx` XSS、`942xxx` SQLi、`943xxx` 会话固定、`944xxx` Java、`949xxx` 阻断汇总。
- 工具：`curl` 7.x–8.x、`grep`、可选 `jq`；WAF 日志格式依 `SecAuditLogFormat`（Native/JSON）而定。

## 权限与前提

- 覆盖测试必须获得书面授权；探针为无害的分类字符串（例如含单引号、尖括号或 `../` 的测试标记），不含可执行脚本、真实命令或数据库写入，不追求绕过。
- 单目标低频（请求间隔 ≥ 1s），避免触发上游限速或占用 WAF 检测资源；测试参数不使用真实业务数据。
- 先确认 WAF 部署位置（反向代理内联、云 WAF、SDK 插件）与工作模式（阻断 `On`/观察 `DetectionOnly`），避免把“观察模式记录”误判为“已拦截”。
- 读取日志与配置需最小权限；审计日志可能含请求体与 Cookie，不粘贴真实敏感内容到公开文件或工单。

## 完整命令

### 1. 识别 WAF 引擎、模式与规则集版本（只读）

```bash
# 配置核对：Nginx ModSecurity 连接器与 CRS 引用、工作模式、异常阈值与审计设置
grep -rnE 'modsecurity\s+(on|off)|modsecurity_rules_file|SecRuleEngine|SecRequestBodyLimit|SecResponseBodyLimit|SecAuditEngine|SecAuditLog|SecAuditLogFormat' "<CONFIG_DIR>" 2>/dev/null | head -n 60

# CRS 版本与配置：crs-setup.conf 中的 SecAction 开关，规则文件目录
grep -rnE 'CRS_VERSION|crs_set_version|setvar:tx\.paranoia_level|setvar:tx\.anomaly_score_threshold|setvar:tx\.inbound_anomaly_score_threshold|setvar:tx\.executing_paranoia_level|SecAction|Include.*crs' "<CRS_CONFIG_DIR>" 2>/dev/null | head -n 60

# 规则文件版本线索（不输出整个规则正文）
ls -1 "<CRS_RULES_DIR>" 2>/dev/null | head -n 20
grep -m1 -E '^\s*SecRule|ver:|CRS' "<CRS_RULES_DIR>/<RULE_FILE>" 2>/dev/null | head -n 5 || true

# ModSecurity 引擎与 CRS 版本可从响应头/错误页间接确认（不依赖无依据的 WAF 指纹头）
curl -sS -D waf_headers.txt -o /dev/null "https://<TARGET_HOST>/"
grep -iE '^(server|x-powered-by|via|x-waf|x-sucuri|x-cdn)' waf_headers.txt || true
```

### 2. 无害分类探针：核对覆盖与模式

```bash
# 分类探针仅为标记字符串，目的是观察是否被规则识别；不含可执行内容
# SQLI：单引号与逻辑运算符文本；XSS：标签样文本；TRAVERSAL：父目录序列；CMD：分号加命令名文本
probes=(
  "sqli|kbx' OR '1'='1"
  "xss|kbx<mark>probe</mark>"
  "traversal|kbx../../etc/passwd"
  "cmd|kbx;id"
  "useragent|kbx-scanner-probe"
)
for item in "${probes[@]}"; do
  name="${item%%|*}"
  val="${item#*|}"
  # -G 拼查询串；--data-urlencode 编码；-o /dev/null 只看状态与时间
  code=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code}' -G \
    -A "$val" -H 'User-Agent: kbx-scanner-probe' \
    "https://<TARGET_HOST>/<SEARCH_PATH>" --data-urlencode "q=${val}")
  printf '%-10s status=%s\n' "$name" "$code"
  sleep 1
done
```

### 3. 审计日志核对与命中字段

```bash
# 检索最近 SQLi/XSS 探针命中的规则与动作（日志路径占位符，不打印完整请求体）
grep -E 'kbx|942100|941100|930100|932100|949110' "<WAF_LOG_DIR>/audit.log" 2>/dev/null | tail -n 5 | cut -c1-300

# JSON 审计日志（若 SecAuditLogFormat JSON）：按 transaction 提取 rule id、action、uri
grep -m 3 '"rule_id"\|"transaction"\|"request"' "<WAF_LOG_DIR>/audit.log" 2>/dev/null | head -c 1200; echo

# 引擎错误日志：规则加载失败、PCRE 限制、请求体截断等
grep -inE 'SecRule|rule.*error|PCRE|ModSecurity.*error|failed to load' "<WAF_ENGINE_LOG>" 2>/dev/null | tail -n 20 || true
```

### 4. 覆盖清单与误报抽样

```bash
# 从审计日志统计命中规则与动作分布（按需调整字段提取，日志为 Native 格式时需解析 section）
grep -oE '\b(9[0-9]{5})\b' "<WAF_LOG_DIR>/audit.log" 2>/dev/null | sort | uniq -c | sort -nr | head -n 20

# 误报抽样：对正常业务文本（中文、标点、代码片段）执行同样探针路径，观察是否 403
curl -sS -o /dev/null -w 'benign_text=%{http_code}\n' -G \
  "https://<TARGET_HOST>/<SEARCH_PATH>" --data-urlencode "q=kbx 正常文本 2026-12-24 a/b"
curl -sS -o /dev/null -w 'benign_json=%{http_code}\n' -X POST \
  -H 'Content-Type: application/json' --data '{"note":"kbx markdown *bold* <br> quote'"'"'"}' \
  "https://<TARGET_HOST>/api/<NOTE_PATH>"
```

覆盖清单（逐类记录“已测/状态/规则 ID/备注”，WAF 厂商规则不同，以下按 CRS 分类）：

| 攻击类型 | 探测入口 | CRS 规则范围（参考） | 记录项 |
| --- | --- | --- | --- |
| SQL 注入 | 查询参数/JSON 字段 | 942xxx + 949110 汇总 | 状态码、命中 rule id、是否阻断 |
| 反射/存储 XSS | HTML 参数、JSON | 941xxx | 命中/漏报/误报 |
| 命令注入/RCE | 查询参数、表单 | 932xxx | 命中/漏报 |
| 路径穿越/LFI | 路径与参数 | 930xxx | 命中/漏报 |
| 远程文件包含/RFI | URL 类参数 | 931xxx | 命中/漏报 |
| SSRF | URL 参数 | 934xxx/厂商规则 | 按产品核对 |
| XXE | XML 请求体 | 944xxx/厂商规则 | 按产品核对 |
| 协议与编码异常 | 畸形请求/双编码 | 920xxx | 命中情况 |
| 反序列化 | Java/PHP 载荷特征 | 944xxx/932xxx | 按产品核对 |
| 扫描器 UA/频率 | UA、请求频率 | 913xxx/厂商规则 | 是否记录/挑战 |

## 预期输出或字段样例

```text
# 阻断模式（SecRuleEngine On，异常阈值默认 5）
sqli       status=403
xss        status=403
traversal  status=403
cmd        status=403
# 审计日志：id "942100" msg "SQL Injection Attack Detected via libinjection" action "blocked" status 403

# 观察模式（SecRuleEngine DetectionOnly）
sqli       status=200
# 审计日志：action "detected"/"pass"，请求到达应用
```

- CRS 常见配置：`SecAction "id:900250,phase:1,nolog,pass,t:none,setvar:tx.blocking_paranoia_level=1"`（示例，字段以实际版本 `crs-setup.conf` 为准）、`tx.anomaly_score_threshold`/入站阈值默认 5；阻断响应由 `949110`/`980130` 汇总规则产生。
- 审计日志字段（JSON 或 Native）：`transaction.transaction_id`、`transaction.request.method`、`transaction.request.uri`、`transaction.request.headers`（脱敏）、`transaction.response.status`、`transaction.messages[].details.ruleId`、`message`、`severity`、`action`。

## 失败或空结果判据

- 所有探针均 `200` 且审计日志无对应规则消息：可能 WAF 未启用、规则文件未加载、`SecRuleEngine DetectionOnly`、异常阈值被调高、或探针路径不在规则检查范围；逐项核对配置与引擎日志，不直接断言“WAF 覆盖全部攻击”。
- 返回 `403` 但审计日志无记录：可能是前置代理/CDN、应用层过滤或 WAF 日志未开启（`SecAuditEngine Off`/日志路径不可写）；检查日志写入权限与磁盘。
- 探针 `.` 字符被业务路由吃掉（例如查询参数未进入被检查的 ARGS）：结合 `REQUEST_BODY`/`ARGS` 覆盖配置判断，必要时更换业务参数名。
- 业务正常请求被 `403`：典型误报，记录 rule id、`msg`、请求特征与业务联系人；处理方式为定向排除（限定规则 ID + 路径/参数/方法）或调整异常阈值并回归，不建议整类关闭规则。
- 响应 `403` 但应用侧仍出现相同请求的访问日志：可能 WAF 在应用之后（响应阶段）或日志记录的是代理转发前副本；核对部署链路与状态码。
- 云 WAF 无法读取规则集版本或本地审计日志：记录为可观测性缺口；从控制台只读查看规则组版本、模式（阻断/监控）与日志投递配置，保存导出证据到 work/。
- 探针触发 429/挑战页：可能速率限制/机器人挑战，不是规则覆盖结论；降频并在授权窗口复测。
- 引擎日志出现 PCRE 限制/规则加载失败：部分规则未生效，覆盖结论不成立，先修复引擎配置或内存/限制。
- 没有基线误报率历史数据：无法评估调优效果；按“变更前 7 天请求量与误报数 → 变更后”记录，不能只填单次抽样。

## 对应事件与日志字段

- WAF/ModSecurity 审计日志：`transaction_id`、`timestamp`、`client_ip`、`host`、`method`、`uri`、`query_string`、`request_headers`（脱敏）、`response_status`、`rule_id`、`message`、`severity`、`action`（block/pass/detected）、`paranoia_level`、`anomaly_score`、`engine_mode`。
- WAF 引擎错误日志：加载失败、规则语法、PCRE/资源限制、审计日志写入失败；字段随引擎版本不同。
- Web 访问日志：`client_ip`（注意边缘真实 IP 或 XFF 解析）、`method`、`uri`、`status`、`bytes`、`request_id`、`user_agent`、`request_time`。
- 应用日志：`request_id`、认证主体、应用层校验结果；与 WAF `transaction_id` 关联用于判断请求是否到达应用。
- 告警与指标建议：按规则类别统计 403 比率、误报率（正常业务被拦）、规则命中 top、检测/阻断模式差异、引擎 5xx 与日志写入失败。

## 来源与许可

- 来源：OWASP Core Rule Set 文档，`https://coreruleset.org/docs/`（配置、异常阈值、偏执等级、规则 ID 范围）；版本：CRS 3.3.x / 4.x 文档，取得时间 2026-12-24；许可：Apache-2.0（规则与文档）。
- 来源：ModSecurity 文档与参考手册，`https://github.com/owasp-modsecurity/ModSecurity/wiki`、`https://modsecurity.org/`；版本：ModSecurity v2.9 / v3.x，取得时间 2026-12-24；许可：Apache-2.0（文档引用核对）。
- 来源：OWASP Cheat Sheet Series，「Web Application Firewall (WAF) Cheat Sheet」相关条目与 CRS 最佳实践，`https://cheatsheetseries.owasp.org/`；版本：在线文档，取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：OWASP Web Security Testing Guide，WSTG-CONF 系列与 WSTG-INPV 系列（测试分类参考），`https://owasp.org/www-project-web-security-testing-guide/`；版本：WSTG v4.2（以官网当前发布版为准），取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 本卡命令、探针与判据为项目补写，按 MIT 许可；仅用于授权目标与隔离靶场，不提供绕过方法。相关机制见库内 [WAF 与 CRS](../Web安全/WAF与CRS/README.md)。

证据状态：文档核对
