# Web 攻击检测规则（SQLi / XSS / 命令注入 / 路径穿越）

适用系统与版本：Sigma 2.x（YAML 规则规范）/ Suricata 7.x（sticky buffer 语法）/ OWASP ModSecurity CRS 4.x / KQL（Azure Monitor、Sentinel 或 SIEM 通用语法）｜ 权限与前提：已采集 Web 访问日志（含 URI 与 query）与 WAF/ModSecurity 审计日志，或已授权在隔离靶场验证规则；规则导入与静态核对不执行攻击载荷 ｜ 完整命令：`python -c`（统计访问日志命中）+ Sigma/Suricata 规则文本（见正文） ｜ 预期输出或字段样例：命中记录包含 `<TARGET_IP>`、`<DOMAIN>`、`uri`/`cs-uri-query`、`ruleId`/`id`、`msg` ｜ 失败或空结果判据：规则未加载、字段映射不匹配（如日志字段叫 `requestUri` 而规则写 `cs-uri-query`）或仅监控静态 URI 不含 query 时，攻击命中数为 0 ｜ 对应事件与日志字段：Web 访问日志字段 `cs-uri-stem`、`cs-uri-query`、`c-ip`、`sc-status`、`cs(User-Agent)`，ModSecurity 字段 `id`、`msg`、`severity`、`matchedData`，Windows Sysmon 事件 ID 1 / 3 与 Windows 安全事件 ID 4688（写卡时核对靶机是否开启）｜ 来源与许可：SigmaHQ Sigma 规范（MIT/D-Mod 等按各规则文件声明）、Suricata 文档（GPLv2）、OWASP ModSecurity Core Rule Set（Apache-2.0）、Microsoft KQL 文档（CC BY 4.0）｜ 证据状态：文档核对

本卡给出访问日志与 WAF 规则方向的对照样本，并与本库机制章节交叉引用：SQL 注入见 [SQL注入与参数绑定](../Web安全/SQL注入与参数绑定/README.md)，跨站脚本见 [XSS与输出编码](../Web安全/XSS与输出编码/README.md)，命令注入见 [命令执行边界](../Web安全/命令执行边界/README.md)，路径穿越见 [路径与文件包含](../Web安全/路径与文件包含/README.md)，WAF 规则集背景见 [WAF与CRS](../Web安全/WAF与CRS/README.md)，日志字段见 [日志与追踪](../Web安全/日志与追踪/README.md)。

## 适用系统与版本

- 日志源：Nginx / Apache / IIS 访问日志（JSON 或 W3C 扩展格式），需包含完整 `uri`（或 `cs-uri-stem` + `cs-uri-query`）、客户端 IP、状态码、User-Agent；仅记录 `cs-uri-stem` 而不记录 query 的通道无法检出参数型 SQLi/XSS/命令注入。
- WAF：ModSecurity 3.x / OWASP CRS 4.x（检测引擎建议先 `SecRuleEngine DetectionOnly` 观察，再切 `On` 阻断）；或云 WAF（规则组与自定义正则规则）。
- 规则引擎：Sigma 规则供后端转换到 Splunk / Elasticsearch / Sentinel；Suricata 规则语法按 Suricata 7.x sticky buffer（`http.uri.raw`、`http.request_body.raw` 等，正则不再写旧式 `/U` 修饰符）。

## 权限与前提

- 只读分析访问日志不需要特权账户；读取 ModSecurity 审计日志（如 `/var/log/modsec_audit.log`）需 `adm`/`root` 或日志组读权限。
- 任何主动回放或复现测试（例如对 `<DOMAIN>` 发送测试载荷）只能在已获授权的隔离靶场进行；本卡默认交付静态规则与日志侧检查。
- 建议保留 URL 解码后的原始请求样本（合成样本即可）用于离线匹配验证，原始日志与敏感参数留在受控环境。

## 完整命令

### 1. 用 Sigma 规则覆盖四类 Web 攻击（访问日志检测方向）

以下三份 YAML 片段为自写示例规则（本库补写，MIT；转换到具体 SIEM 时需核对字段映射）。可保存为 `<RULE_PATH>`（例如 `web_sqli_xss.yml`、`web_cmdi_traversal.yml`），在隔离测试环境用 `sigma convert -t <BACKEND> -p <PIPELINE> <RULE_PATH>` 转换（具体后端插件名以 `sigma list plugins` 输出为准）。

```yaml
# web_sqli_xss.yml：SQLi 与 XSS 的 URI/query 特征（合成检测规则，非上游原文）
title: Web URI SQL Injection Pattern
id: 7a5b0001-1111-4a11-8000-000000000101
status: experimental
logsource:
    category: webserver
detection:
    sel_union:
        cs-uri-query|contains|all:
            - 'union'
            - 'select'
    sel_error:
        cs-uri-query|contains:
            - "' or '1'='1"
            - "' OR '1'='1"
            - 'or 1=1--'
            - 'sleep('
            - 'benchmark('
    sel_quote:        # 单引号后跟注释或常见 SQL 关键字，减少普通撇号误报
        cs-uri-query|re: "(?i)(%27|')(%20|\+|\s)*(--|#|/\*|;|or\b|and\b)"
    condition: sel_union or sel_error or sel_quote
falsepositives:
    - 搜索框、代码片段分享、数学或文本编辑接口中用户合法输入 SQL 教学样例
level: medium

---
title: Web Reflected XSS Pattern In URI
id: 7a5b0001-1111-4a11-8000-000000000102
status: experimental
logsource:
    category: webserver
detection:
    sel_tag:
        cs-uri-query|contains|all:
            - '<'
            - 'script'
    sel_handler:
        cs-uri-query|re: '(?i)(%3c|<)[a-z]+[^>]*on(error|load|click|mouseover)='
    sel_proto:
        cs-uri-query|contains|all:
            - 'javascript:'
            - 'alert('
    condition: 1 of sel_*
falsepositives:
    - 前端富文本预览或模板调试参数（需结合业务 URI 白名单）
level: medium
```

```yaml
# web_cmdi_traversal.yml：命令注入与路径穿越特征（合成检测规则，本库补写，MIT）
title: Web Command Injection In URI
id: 7a5b0001-1111-4a11-8000-000000000201
status: experimental
logsource:
    category: webserver
detection:
    sel_shell:
        cs-uri-query|re: '(?i)(;|%3b|\||%7c|&&|%26%26|`|\$\()[^ ]{0,20}(cat|whoami|id|uname|wget|curl|powershell|cmd\.exe|bash|sh)(%20|\+|\s|$|/)'
    sel_traversal_guard:   # 作为命令执行痕迹的补充特征
        cs-uri-query|contains:
            - '/etc/passwd'
            - 'win.ini'
            - 'cmd.exe'
    condition: sel_shell or sel_traversal_guard
falsepositives:
    - 运维诊断接口或安全培训靶场（应限制来源 IP 并单独分级）
level: high

---
title: Web Path Traversal Pattern
id: 7a5b0001-1111-4a11-8000-000000000202
status: experimental
logsource:
    category: webserver
detection:
    sel_dotdot:
        cs-uri-stem|contains:
            - '../'
            - '..%2f'
            - '%2e%2e%2f'
            - '..%252f'   # 双重 URL 编码
            - '%252e%252e' # 双重编码点号
            - '..\\'
            - '..%5c'
        cs-uri-query|contains:
            - '../../../../'
            - '..%2f..%2f'
            - '..\\'
            - '/etc/passwd'
            - 'boot.ini'
    condition: sel_dotdot
falsepositives:
    - 未做路径规范化的正常下载参数（如合法相对目录拼接）需结合响应状态与后端归一化日志判断
level: medium
```

### 2. Suricata 网络侧规则示例（HTTP URI 明文方向）

适用于 Suricata 7.x 镜像流量或 TAP 口（HTTPS 未解密时 `http.uri.raw` 不可见，需放在 TLS 终止之后的代理镜像侧）。保存为 `<RULE_PATH>`（如 `local.rules`），行首规则 ID 使用本地段 `<RULE_SID>`（如 `1000001` 起，避免与 ET/官方规则冲突）：

```suricata
alert http $EXTERNAL_NET any -> $HOME_NET any (msg:"LOCAL SQLi UNION SELECT in HTTP URI"; flow:established,to_server; http.uri.raw; content:"union"; nocase; pcre:"/union\s+(all\s+)?select/i"; classtype:web-application-attack; sid:<RULE_SID>; rev:1; metadata:mitre_attack_id T1190;)
alert http $EXTERNAL_NET any -> $HOME_NET any (msg:"LOCAL XSS script tag in HTTP URI"; flow:established,to_server; http.uri.raw; pcre:"/(?:%3c|<)script(?:%3e|>|[\s])/i"; classtype:web-application-attack; sid:<RULE_SID>; rev:1; metadata:mitre_attack_id T1190;)
alert http $EXTERNAL_NET any -> $HOME_NET any (msg:"LOCAL OS command injection separator in HTTP URI"; flow:established,to_server; http.uri.raw; pcre:"/(?:;|%3b|\||%7c|&&|%26%26)(?:%20|\+|\s)*(?:cat|id|whoami|uname|wget|curl|powershell|cmd\.exe)\b/i"; classtype:web-application-attack; sid:<RULE_SID>; rev:1; metadata:mitre_attack_id T1190;)
alert http $EXTERNAL_NET any -> $HOME_NET any (msg:"LOCAL Path traversal sequence in HTTP URI"; flow:established,to_server; http.uri.raw; content:".."; pcre:"/(?:\.\.\/|\.\.\\|%2e%2e%2f|%2e%2e\/|\.\.%2f|%252e%252e%252f)/i"; classtype:web-application-attack; sid:<RULE_SID>; rev:1; metadata:mitre_attack_id T1190;)
```

规则要点说明：
- `flow:established,to_server` 限定已建立 TCP 连接中的客户端请求方向，减少响应流量误匹配。
- `http.uri.raw` 匹配未经 Suricata 归一化的原始 URI，能保留 `%2f`、`%252e` 等编码特征供双重编码检测；注意有些代理会先做归一化，应同时观察 `http.uri`（归一化后）的差异。
- `<RULE_SID>` 为占位符；实际写 `.rules` 文件时四条规则使用不同整数 SID（如 `1000001`–`1000004`）。

### 3. OWASP CRS / WAF 规则方向对照与配置检查

- 规则族方向（CRS 4.x 编号族，具体规则 ID 随版本调整，以 `crs-setup.conf` 和规则文件为准）：
  - SQL 注入：`942xxx` 族（如 942100 基于 libinjection 的 SQLi 检测；PL2/PL3 收紧报错注入与注释符变体）。
  - XSS：`941xxx` 族（libinjection XSS 与事件处理器、标签特征；PL1 覆盖常见向量，PL2+ 覆盖编码与冷门向量）。
  - 远程命令执行（RCE）：`932xxx` 族（Unix/Windows 命令注入、PowerShell/Shell 关键字与参数组合；932xxx 在 PL1 启用核心命令注入，PL2/PL3 补充更多变体）。
  - 本地文件包含 / 路径穿越（LFI）：`930xxx` 族（`../` 遍历、敏感文件路径与目录遍历归一化匹配）。
- 检查 ModSecurity 与 CRS 加载配置（Linux，只读）：

```bash
# <MODSEC_CONF> 示例为 /etc/modsecurity/modsecurity.conf，<APACHE_CONF_DIR> 示例为 /etc/apache2
# 1. 查看引擎模式（DetectionOnly 只记录不拦截，On 才阻断）
grep -nE '^\s*SecRuleEngine' <MODSEC_CONF>

# 2. 查看 CRS 规则文件是否被 Include 以及 Paranoia Level 设置
grep -rnE 'Include .*crs|paranoia-level|tx\.paranoia_level' <APACHE_CONF_DIR> /etc/modsecurity/ 2>/dev/null

# 3. 查看 WAF 审计日志中规则命中统计（字段 msg、id、severity）
# <MODSEC_AUDIT_LOG> 示例为 /var/log/modsec_audit.log
grep -oE '\[id "[0-9]+"\]' <MODSEC_AUDIT_LOG> | sort | uniq -c | sort -nr | head -n 20
```

- PowerShell 侧（若 Web 日志在 Windows 本地，用 `<LOG_PATH>` 指向 IIS `u_ex*.log` 目录，如 `C:\inetpub\logs\LogFiles\W3SVC1`）：

```powershell
# $LogDir 替换为实际 IIS 日志目录；只读扫描最近 5 个日志文件中含典型攻击特征的请求行
$LogDir = '<LOG_PATH>'
$pattern = '(?i)(union.{0,20}select|\x27\s*or\s*\x27?1\x27?\s*=\s*\x27?1|<script|onerror=|\.\./|\.\.%2f|%252e|;\s*(cat|id|whoami)\b)'
Get-ChildItem -Path $LogDir -Filter 'u_ex*.log' |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 5 |
    Select-String -Pattern $pattern |
    ForEach-Object { '{0}:{1}: {2}' -f $_.Path, $_.LineNumber, ($_.Line.Substring(0, [Math]::Min(200, $_.Line.Length))) }
```

### 4. KQL 方向查询（Sentinel / Azure Monitor / 支持 KQL 的 Web 日志表）

表名与字段名按实际日志表替换：WAF 防火墙日志表 `AzureDiagnostics`（字段 `requestUri_s`、`action_s`、`ruleName_s`、`details_msg_s`）或自定义访问日志表 `<WEB_LOG_TABLE>`：

```kusto
// <WEB_LOG_TABLE> 替换为实际访问日志表；requestUri 为含 query 的完整请求路径字段
let WebUriRegex = @'(?i)(union\s+(all\s+)?select|(\x27|%27)\s*or\s*(\x27|%27)?1(\x27|%27)?\s*=|<script|%3cscript|on(error|load)\s*=|\.\./|%2e%2e(%2f|/|\\)|%252e|\||%7c|;|%3b)\s*(cat|id|whoami|powershell|cmd)';
<WEB_LOG_TABLE>
| where isnotempty(requestUri) and requestUri matches regex WebUriRegex
| summarize HitCount = count(), LastSeen = max(TimeGenerated) by ClientIP, requestUri
| order by HitCount desc
| take 50
```

## 预期输出或字段样例

以下均为合成示例（IP 使用 RFC 5737 文档网段）：

1. ModSecurity 审计日志命中片段（字段以文本键值对呈现）：
   ```text
   --SYNTH01-A-- H (http://<DOMAIN> 192.0.2.44 51234 <SERVER_IP> 443) 20261224T120000+0000 ...
   Message: Warning. detected SQL Injection Attack ... [file "/etc/modsecurity/crs/rules/REQUEST-942-APPLICATION-ATTACK-SQLI.conf"] [line "123"] [id "942100"] [msg "SQL Injection Attack Detected via libinjection"] [severity "CRITICAL"] [uri "/api/items?id=1%27%20OR%201%3D1--"] [matchedData "..."]
   ```
2. PowerShell `Select-String` 输出样例（合成）：
   ```text
   C:\inetpub\logs\LogFiles\W3SVC1\u_ex261224.log:1520: 2026-12-24 12:00:01 192.0.2.10 GET /api/search q=%3Cscript%3Ealert(1)%3C%2Fscript%3E 200 0 0 512 388 <TARGET_IP> Mozilla/5.0
   ```
3. Suricata `eve.json` 告警字段样例（合成）：
   ```json
   {"timestamp":"2026-12-24T12:00:05.000000+0000","event_type":"alert","src_ip":"192.0.2.44","dest_ip":"<SERVER_IP>","alert":{"signature_id":1000001,"signature":"LOCAL SQLi UNION SELECT in HTTP URI","category":"Web Application Attack","severity":1},"http":{"http_method":"GET","url":"/api/items?id=1%20UNION%20SELECT%201,2"}}
   ```
4. 判读原则：WAF 命中（`id`/`ruleName` 命中）只说明规则匹配，**拦截结果**由 `action`/`sc-status`/引擎模式决定（`DetectionOnly` 或 `action:log,pass` 时即使命中也不阻断）；业务影响需另行确认是否到达应用并执行。

## 失败或空结果判据

- **空结果但有攻击测试流量**：
  1. 检查字段名：Nginx 默认 `$request` 包含方法+URI+协议，若规则只匹配 `cs-uri-query` 而采集器只映射了 `request` 字段，需改字段或加 `request` 字段映射。
  2. 检查采集位置：放在 CDN/反向代理之前采集，或代理重写 URI 后入库，原始 query 会被覆盖；应核对代理透传配置与代理日志字段。
  3. 检查日志级别：ModSecurity `SecAuditEngine` 若为 `Off` 或 `RelevantOnly` 但未配置 `SecAuditLogRelevantStatus`，部分非拦截匹配不会落审计日志。
  4. 检查 HTTPS：Suricata 在未解密的 TLS 链路上看不到 HTTP URI，命中数为 0 属于观测位置限制，不能据此判定无攻击。
  5. 检查编码绕过：单层 `%27`、大小写混合、注释符 `/*!...*/`、JSON Unicode 转义 `\u0027` 不在简单子串规则内时漏报；优先使用 libinjection（CRS 942100/941100 方向）或多层解码后的正则。
- **误报过多**：按业务 URI 路径 + 参数名收窄，而不是直接删除规则族；先统计 Top 命中 URI 与 `matchedData`，确认是否为业务合法语法（如代码搜索、正则测试接口）。
- **权限不足**：Linux 读取 `/var/log/` 下日志报 `Permission denied` 时用 `sudo`（需授权）或将日志转发到集中日志平台后查询；Windows IIS 日志默认仅 `Administrators` 可读。

## 对应事件与日志字段

- 日志路径占位符：
  - IIS：`<LOG_PATH>`（典型模式 `<LOG_PATH>/u_ex<YYMMDD>.log`），字段 `date time s-ip cs-method cs-uri-stem cs-uri-query s-port cs-username c-ip cs(User-Agent) sc-status sc-substatus sc-win32-status`。
  - Nginx/Apache：`<LOG_PATH>`（如 `/var/log/nginx/access.log`），建议 JSON 格式字段 `remote_addr`、`time_local`、`request_method`、`request_uri`（含 query）、`status`、`body_bytes_sent`、`http_user_agent`、`http_x_forwarded_for`（注意 XFF 可被客户端伪造，只有可信代理覆写时才可采信）。
- ModSecurity 审计日志：`<MODSEC_AUDIT_LOG>`；关键字段 `id`（规则编号）、`msg`（规则说明）、`severity`、`data`/`matchedData`、`uri`、`hostname`、`tx`（CRS 变量集合）。
- 主机侧关联（仅当规则或靶场环境确认开启审计时，否则写卡时核对）：
  - Sysmon 事件 ID 1（ProcessCreate，`CommandLine`、`ParentCommandLine`、`Image` 字段）：若 Web 命令注入成功拉起子进程（如 `w3wp.exe`/`nginx`/`php-fpm` 派生 `cmd.exe`/`sh`/`curl`），这是命令注入落地的强信号。
  - Sysmon 事件 ID 3（NetworkConnect，`SourceIp`、`DestinationIp`、`DestinationPort`、`Image` 字段）：Web 进程外联下载载荷（配合命令注入特征）。
  - Windows 安全日志事件 ID 4688（进程创建，`NewProcessName`、`CommandLine`；需在审核策略中启用进程创建审计并开启命令行包含策略）或 Linux auditd `type=EXECVE`（字段 `exe`、`cmdline`/`proctitle`，如 `ausearch -k <KEY>` 配置后查 syscall execve）。
- 占位符统一：`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<HOSTNAME>`、`<EVENT_ID>`、`<LOG_PATH>`、`<RULE_PATH>`、`<MODSEC_CONF>`、`<MODSEC_AUDIT_LOG>`、`<RULE_SID>`。

## 来源与许可

- Sigma Rule Specification / sigma-cli 文档（SigmaHQ），https://github.com/SigmaHQ/sigma-specification 与 https://github.com/SigmaHQ/sigma-cli ；版本：2026-12-24 访问的在线文档（离线环境以工具 `sigma --help` 为准）；许可：规范 CC0/文档声明、SigmaHQ 规则库多为 MIT 或 Detection Rule License（按单个规则文件头声明，本卡 YAML 为本库自写示例，MIT）；适用条件：需按目标 SIEM 配置字段映射（field map / pipeline）。
- Suricata User Guide（Open Information Security Foundation），https://suricata.io/documentation/ ；版本：Suricata 7.x 文档，取得时间 2026-12-24；许可：GPL-2.0（文档与规则集另有声明，本卡 Suricata 规则为本库自写示例，MIT）；适用条件：仅 HTTP 明文或 TLS 解密后流量，`http.uri.raw` 在 Suricata 7.x sticky buffer 下使用。
- OWASP ModSecurity Core Rule Set（OWASP / Trustwave 等贡献者），https://coreruleset.org/docs/ ；版本：CRS 4.x 文档，取得时间 2026-12-24；许可：Apache License 2.0；适用条件：规则族编号（930xxx/932xxx/941xxx/942xxx）为分类方向，具体规则 ID 与 Paranoia Level 以部署版本为准。
- Microsoft Learn — KQL 查询参考与 Azure WAF 日志（Microsoft），https://learn.microsoft.com/en-us/azure/azure-monitor/logs/log-query-overview ；版本：2026-12-24 在线文档；许可：Creative Commons Attribution 4.0（CC BY 4.0）；适用条件：KQL 表名与字段需按实际日志工作区核对。

## 证据状态

证据状态：文档核对

本卡规则、正则与字段说明按上述官方规范与语法文档静态核对编写；未在真实靶场或生产 WAF 上执行回放验证，具体 SIEM 字段名与 WAF 动作需部署前在隔离环境复验。
