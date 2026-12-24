# Host 头与开放重定向检测

适用系统与版本：反向代理/负载均衡（Nginx、Envoy、Traefik、云 LB/ALB）与应用日志（JSON 访问日志优先），Sigma 规范 v2.1.0（pySigma 0.x 转换）与 KQL（Microsoft Sentinel/Log Analytics 或兼容引擎）｜ 权限与前提：具备代理访问日志、应用重定向日志的只读检索权限；需先向业务方确认允许域名基线与可信代理清单（配置项核对参见 `B-WEB-15`）；仅离线查询 `<LOG_PATH>` 日志或在授权测试环境做探测，不对第三方网站发起探测 ｜ 完整命令：见下文「完整命令」（Python 离线扫 JSONL 日志、KQL 检索、Sigma 规则与 Nginx 日志格式/边缘基线配置）｜ 预期输出或字段样例：`host`/`http_host`、`x_forwarded_host`、`status`（301/302/303/307/308）、`location` 命中外部非允许域、带 `@` 用户信息或反斜杠的跳转目标（见下文合成样例）｜ 失败或空结果判据：日志未记录 Host/Location/X-Forwarded-Host、代理覆盖了客户端原始头、时区不一致导致关联不到上游或 0 条命中不等于无问题（需先跑已知样本自测解析器）｜ 对应事件与日志字段：代理访问日志字段 `request_headers.host`/`http_host`、`http_x_forwarded_host`、`forwarded`、`referer`、`http_referer`、`sent_http_location`/`location`、`status`、`request_uri`、`request_id`；无固定 Windows `<EVENT_ID>`（主机侧写 `<EVENT_ID>` 或应用自定义审计码），日志文件路径 `<LOG_PATH>`、规则路径 `<RULE_PATH>` ｜ 来源与许可：OWASP Web Security Testing Guide（开放重定向/Host Header 测试思路）、OWASP Cheat Sheet、Nginx 官方日志模块文档、Sigma 规范 v2.1.0，取得时间 2026-12-24；OWASP CC BY-SA 4.0、Nginx 文档许可按上游、Sigma Public Domain，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AUDIT-01`。配置基线对照见 [../../Web检查卡/代理网关配置.md](../../Web检查卡/代理网关配置.md)（`B-WEB-15`）与 [../../Web检查卡/日志审计.md](../../Web检查卡/日志审计.md)（`B-WEB-18`）；Host 头机制与网关解析差异见 [../Host与重定向/README.md](../Host与重定向/README.md)、[../代理与请求解析/README.md](../代理与请求解析/README.md)；规则字段规范见 [../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md)。

## 适用系统与版本

- 日志来源：Nginx/Apache/Envoy/Traefik 访问日志、API 网关与 WAF 请求日志、应用结构化审计日志（如记录 `redirect_to` 的业务审计事件）。
- 两种不同机制需要分开检测：
  - **Host / X-Forwarded-Host 异常**：入站请求的 `Host` 或客户端注入的 `X-Forwarded-Host`/`Forwarded` 头偏离业务允许域名。危害场景是 Host 头投毒——应用用 `Host` 拼接密码重置链接、绝对 URL 或写进缓存（缓存投毒），导致受害者收到指向外部域名的重置链接或页面被缓存污染。仅看 HTTP 状态码发现不了 Host 投毒，必须看请求头字段值。
  - **开放重定向**：应用根据请求参数（常见参数名 `next`、`redirect`、`returnUrl`、`return_to`、`url`、`continue`、`redirect_uri` 非 OAuth 严格白名单场景等）设置响应 `Location` 跳转到外部域名。响应状态码为 `301`、`302`、`303`、`307`、`308` 且 `Location` 解析出的目标主机不在允许域名集合中。
- 解析差异陷阱（攻击者常利用应用与代理/WAF 对 URL 解析不一致绕过字符串黑名单）：
  - **用户信息分隔符 `@`**：`https://app.example.com@evil.test/` 的真实主机是 `evil.test`，但简单 `startswith("https://app.example.com")` 会判成合法。
  - **双斜杠相对引用 `//evil.test/`**：没有 scheme，浏览器按当前协议跳到 `evil.test`。
  - **反斜杠 `\` 与编码斜杠**：`/\evil.test`、`%5c%5cevil.test`、`%2f%2fevil.test`，部分浏览器或框架规范化后等价于 `//evil.test`。
  - **多个同名头或绝对请求行**：代理与后端对重复 `Host` 头（取第一个还是最后一个）和 `GET http://evil.test/ HTTP/1.1`（absolute-form request-target）取值不同。日志里如果只记一个头，需依赖代理层原始字段记录。

## 权限与前提

- 只读分析：本卡离线 Python 脚本与 KQL/Sigma 查询只读取已落盘的 `<LOG_PATH>` 日志或只读日志平台索引，不发主动攻击请求。若要在隔离授权环境验证规则命中，自行构造请求只打自有靶场域名（如 `https://<DOMAIN>/login?next=https://external.example.invalid/`），外部目标用保留无效后缀 `.invalid` 或自建受控接收端，不用真实第三方域做跳转落点。
- 字段可见性前提：
  - 默认 Nginx `combined` 日志格式**不记录** `Host`（只记录请求行里的路径）、`X-Forwarded-Host` 和 `Location` 响应头——只依赖默认格式日志会发现这两类字段全为空，必须先核对日志采集字段。
  - 代理若把客户端 `X-Forwarded-Host` 直接透传并原样记录，看到的 `x_forwarded_host` 才代表客户端输入；若代理把该头覆盖为上游内部名（如 `upstream.local`），原始值需在边缘入口网关日志读取。
- 域名基线维护：允许域名列表应写精确主机名（如 `app.example.com`、`api.example.com`）或严格受控的后缀规则（如 `.example.com` 精确匹配根域 `example.com` 本身或其子域），禁止用模糊子串 `contains("example.com")` 匹配（`example.com.evil.test` 或 `notexample.com` 都会命中子串）。
- 占位符：`<LOG_PATH>`（JSONL 日志文件路径）、`<DOMAIN>`（业务主域名，示例用 `example.com`/`app.example.com`）、`<TARGET_IP>`（来源 IP，示例仅用 `192.0.2.x`、`198.51.100.x`、`203.0.113.x`）、`<RULE_PATH>`（Sigma YAML 文件路径）、`<EVENT_ID>`（若映射到 SIEM/安全事件索引的事件编号字段）。

## 完整命令

### 1. 代理日志字段补齐参考（Nginx log_format 与默认 vhost 基线方向）

以下为配置参考片段（不是直接覆盖生产配置的命令；修改配置须经变更流程并用 `nginx -t` 语法检查后由运维 reload）：

```nginx
# 只记录必要观测字段：同时记录 $http_host（原始 Host 头，含端口/大小写）与 $host（规范化后的主机名，不含端口）
log_format security_json escape=json
  '{"time":"$time_iso8601","remote_addr":"$remote_addr","status":$status,'
  '"method":"$request_method","uri":"$request_uri","http_host":"$http_host","host":"$host",'
  '"x_forwarded_host":"$http_x_forwarded_host","forwarded":"$http_forwarded","xff":"$http_x_forwarded_for",'
  '"referer":"$http_referer","location":"$sent_http_location","request_id":"$request_id",'
  '"upstream_addr":"$upstream_addr","request_time":$request_time}';

access_log /var/log/nginx/access.json.log security_json;

# 边缘基线方向：HTTP 默认兜底 server 拒绝未匹配 server_name 的请求；HTTPS 需结合证书/SNI 策略单独配置 default_server
server {
    listen 80 default_server;
    server_name _;
    return 444;
}
```

参数就地说明：`$http_host` 是客户端发来的原始 `Host` 头值（若客户端发送 `Host: App.Example.com:443`，`$http_host` 保留大小写与端口），`$host` 是 Nginx 规范化并去掉端口后的主机名（若无 Host 头则取 server_name 第一个值）——两个字段都记才能识别「多个 Host 头 / 大小写变形 / 带奇怪端口或用户名字符」的解析异常；`$sent_http_location` 是最终发给客户端的 `Location` 响应头（`$upstream_http_location` 是上游返回给代理的原始值，两者同时记可观察代理改写重定向的行为）；`444` 是 Nginx 特有非标准状态码（立即关闭连接不返回响应体），只对 HTTP 监听块直接生效，HTTPS 默认块需按 Nginx 版本（如 1.19.4+ 的 `ssl_reject_handshake on;`）设计。

### 2. 离线 Python 脚本扫描 JSONL 日志（可复制保存后本地运行）

把下面代码保存为 `<RULE_PATH>` 同目录或工作目录中的 `host_redirect_audit.py`（脚本本身只读 `<LOG_PATH>`，不联网），执行：
`python host_redirect_audit.py <LOG_PATH> example.com,app.example.com`

```python
import json
import re
import sys
from urllib.parse import unquote, urlsplit

# 参数：<LOG_PATH>（JSONL 文件，每行一条访问记录），<ALLOWED>（逗号分隔的允许根域或主机名）
LOG_PATH = sys.argv[1]
ALLOWED = [d.strip().lower().lstrip('.') for d in sys.argv[2].split(',') if d.strip()]
REDIRECT_CODES = {301, 302, 303, 307, 308}
PARAM_KEYS = re.compile(r'(?i)[?&](next|redirect|returnurl|return_to|url|continue)=([^&#]*)')


def host_allowed(host):
    """严格按精确匹配或点号边界后缀匹配允许域名，拒绝 example.com.evil.test 之类拼接。"""
    if not host:
        return False
    h = host.strip().lower().rstrip('.')
    if ':' in h and not h.startswith('['):  # 去掉端口（IPv6 字面量另算，业务基线一般不用 IP 字面量）
        h = h.split(':', 1)[0]
    return any(h == d or h.endswith('.' + d) for d in ALLOWED)


def target_host(loc):
    """解析 Location；处理编码斜杠与反斜杠，并提取真实目标主机（urlsplit 正确处理 userinfo@host）。"""
    raw = (loc or '').strip()
    decoded = unquote(unquote(raw)).replace('\\', '/')
    # 把反斜杠统一为 / 后，开头的 //evil.test 变成 scheme-relative URL
    s = decoded
    if s.startswith('//'):
        s = 'https:' + s
    if not re.match(r'(?i)^https?://', s):
        return None, 'relative_or_nonhttp'
    p = urlsplit(s)
    return p.hostname, 'absolute'


with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
    for lineno, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        hh = str(r.get('http_host') or r.get('host') or '')
        xfh = str(r.get('x_forwarded_host') or r.get('http_x_forwarded_host') or '')
        status = int(r.get('status') or 0)
        loc = r.get('location') or r.get('sent_http_location') or ''
        reasons = []
        if hh and not host_allowed(hh):
            reasons.append(f'Host 不在允许基线: {hh}')
        if xfh and not host_allowed(xfh):
            reasons.append(f'X-Forwarded-Host 不在允许基线: {xfh}')
        if status in REDIRECT_CODES and loc:
            thost, kind = target_host(loc)
            if thost and not host_allowed(thost):
                reasons.append(f'{status} 跳转到外部主机: {thost} (Location={loc})')
            elif kind == 'relative_or_nonhttp' and re.match(r'(?i)^\s*[/\\]{2}|^[a-z][a-z0-9+.-]*:', loc):
                # 非 http(s) 的危险 scheme（如 javascript:，现代浏览器对 Location 多不执行，但需核查应用输出）或变形斜杠
                reasons.append(f'重定向目标 scheme/斜杠异常: {loc}')
        # 请求参数里出现指向外部 URL 的跳转参数：作为尝试性线索记录（尝试不等于最终跳转成功，结合 status/location 二次判断）
        m = PARAM_KEYS.search(str(r.get('uri') or r.get('request_uri') or ''))
        if m and not (status in REDIRECT_CODES):
            cand = unquote(m.group(2))
            thost, _ = target_host(cand)
            if thost and not host_allowed(thost):
                reasons.append(f'重定向参数含外部域但未观察到跳转(需核对是否前端跳转): param={m.group(1)}, host={thost}')
        if reasons:
            print(json.dumps({'line': lineno, 'time': r.get('time') or r.get('ts'), 'src_ip': r.get('remote_addr') or r.get('src_ip'), 'reasons': reasons}, ensure_ascii=False))
```

参数就地说明：`ALLOWED` 传入根域 `example.com` 会允许 `example.com` 与任意 `*.example.com`（`.endswith('.' + d)` 保证是点号边界，所以 `notexample.com` 不会误判合法）；若只允许特定子域，直接传入完整主机名列表如 `app.example.com,api.example.com`。`urlsplit(...).hostname` 会自动剥离 `user:pass@` 用户信息取 `@` 后面的真实主机，因此 `https://app.example.com@evil.test/` 会被正确识别为 `evil.test`。`PARAM_KEYS` 只匹配常见参数名，具体业务参数名应按代码审计结果补充到正则。

### 3. KQL 检索示例（Log Analytics / Sentinel 风格，按实际字段名映射）

```kusto
// 假设日志表名为 WebAccessLogs（实际按自定义表名替换），字段名需映射到本表实际列名
let AllowedDomains = dynamic(["app.example.com", "api.example.com"]); // 精确允许域名清单
WebAccessLogs
| where TimeGenerated > ago(24h)
| extend HostHdr = tostring(http_host), XFH = tostring(x_forwarded_host)
| extend HostOnly = tolower(split(HostHdr, ":")[0])
| extend XFHOnly = tolower(split(XFH, ":")[0])
| extend Loc = tostring(location), Status = toint(status)
| extend LocDecoded = replace_all("\\", "/", tostring(unescape(UrlDecode(UrlDecode(Loc)))))
// 提取 Location 中的主机部分：兼容 http://、https:// 与 // 开头的 scheme-relative 地址
| extend LocUrl = iff(LocDecoded startswith "//", strcat("https:", LocDecoded), LocDecoded)
| extend LocHost = tolower(extract(@"^[a-zA-Z][a-zA-Z0-9+.-]*://(?:[^/@\s]+@)?([^/:?#\s]+)", 1, LocUrl))
| extend LocIsExternal = Status in (301,302,303,307,308) and isnotempty(LocHost)
    and LocHost !in~ (AllowedDomains)
    and not(LocHost has_suffix ".example.com") // 若允许整个子域后缀，写点号边界后缀；生产改为参数化域名列表
| project TimeGenerated, RemoteAddr, HostHdr, XFH, Status, Loc, LocHost, Reason = "OpenRedirectExternal"
| union (
    WebAccessLogs
    | where TimeGenerated > ago(24h)
    | extend HostOnly = tolower(split(tostring(http_host), ":")[0])
    | where HostOnly !in~ (AllowedDomains) and not(HostOnly has_suffix ".example.com")
    | project TimeGenerated, RemoteAddr, HostHdr = tostring(http_host), XFH = tostring(x_forwarded_host), Status = toint(status), Loc = tostring(location), LocHost = "", Reason = "HostNotInBaseline"
)
```

参数就地说明：示例里 `AllowedDomains` 用于精确匹配，`has_suffix ".example.com"` 是后缀示例（把 `example.com` 换成你的业务根域，不要保留示例域名上线）；`UrlDecode` 在 KQL 中做 URL 解码（双层解码嵌套写两遍 `UrlDecode(...)`），不同 KQL 方言如 Splunk SPL 需改用 `urldecode()` 和 `rex` 提取正则；上线前把 `!in~` 的列表抽成动态管理的外部表/函数，避免硬编码维护困难。

### 4. Sigma 规则示例（Web/Proxy 日志源）

保存为 `<RULE_PATH>`（两条独立规则用 `---` 分隔，分别部署调优），离线转换校验命令参考：`sigma convert -t splunk <RULE_PATH>`（需本机已装 pySigma 与后端插件，字段映射与转换差异见 [Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md)）。注意把示例域 `example.com` 替换为业务真实允许域；若后端日志的状态码字段叫 `sc` 或 `http.response.status_code`，把 `status` 改为实际字段名。

```yaml
title: HTTP Response Redirect Location Points To Non-Allowlisted External Host
id: 3c1e9f62-4b71-4c08-a512-9e0d2f7a1b44
status: experimental
logsource:
  category: web
  product: generic
detection:
  status_redirect:
    status:
      - 301
      - 302
      - 303
      - 307
      - 308
  loc_external:
    location|re: '(?i)^\s*(?:https?:)?(?://|\\\\)[^/\s]+'
  filter_allowed:
    location|re: '(?i)^\s*(?:https?:)?//(?:[a-z0-9-]+\.)*example\.com(?::\d+)?(?:/|$)'
  condition: status_redirect and loc_external and not filter_allowed
fields:
  - host
  - x_forwarded_host
  - referer
  - status
  - location
level: medium
falsepositives:
  - 合法外部 SSO/OAuth/支付回跳域名（应使用精确主机白名单或按 URI 路径限定回调接口，而非放开所有跳转）
---
title: HTTP Host Or X-Forwarded-Host Header Outside Allowlist
id: 5d2a8c31-9f0e-4a77-b831-4f6c2e9a8d10
status: experimental
logsource:
  category: web
  product: generic
detection:
  filter_host_ok:
    host|re: '(?i)^\s*(?:[a-z0-9-]+\.)*example\.com(?::\d+)?\s*$'
  filter_xfh_absent_or_ok:
    x_forwarded_host|re: '^\s*$'
  condition: not filter_host_ok or not filter_xfh_absent_or_ok
fields:
  - host
  - x_forwarded_host
  - status
  - uri
level: low
falsepositives:
  - 健康检查用 IP、127.0.0.1、localhost 或内部容器服务名作为 Host（对特定健康检查路径 + 来源监控网段放行）
  - 多租户系统存在未纳入静态正则的大量客户自定义域名（改用 SIEM 外部资产表动态匹配而非硬编码正则）
```

正则写法注意：`loc_external` 检查以 `http(s)://` 或 `//` 或 `\\` 开头的 `Location`，`filter_allowed` 仅放行 `*.example.com` 主机部分——若 `Location` 是 `https://app.example.com@evil.test/`，`filter_allowed` 正则中主机部分后紧跟的是 `@` 而不是 `(?::\d+)?(?:/|$)`，所以不会被放行，正确报出外部跳转。X-Forwarded-Host 分支规则条件是「Host 不匹配精确白名单，或 X-Forwarded-Host 存在（非空）」——若你的网关本来就会给所有合法请求写入可信 `X-Forwarded-Host`，需要把规则改成比对 `X-Forwarded-Host` 与 `Host` 是否一致且都在允许基线内，而不是直接对所有非空 `x_forwarded_host` 告警（默认规则设低级别 `level: low` 并先灰度观察）。

## 预期输出或字段样例

以下为合成 JSONL 行样例（域名使用 `example.com` 与 `.invalid`/`.test` 保留测试后缀，IP 用文档网段）：

1. Host 异常样例（合成）：
   `{"time":"2026-12-24T02:10:11Z","remote_addr":"192.0.2.18","http_host":"evil.test","x_forwarded_host":"app.example.com","status":200,"uri":"/reset-password","location":""}`
   → Python 脚本输出：`{"line": 1, "time": "2026-12-24T02:10:11Z", "src_ip": "192.0.2.18", "reasons": ["Host 不在允许基线: evil.test"]}`
2. 开放重定向跳转样例（合成）：
   `{"time":"2026-12-24T02:11:03Z","remote_addr":"203.0.113.77","http_host":"app.example.com","x_forwarded_host":"app.example.com","status":302,"uri":"/login?next=https%3A%2F%2Fevil.test%2F","location":"https://evil.test/"}`
   → 同时命中 `302 跳转到外部主机: evil.test` 与 `X-Forwarded-Host` 为空时 XFH 检查跳过。
3. 绕过黑名单的 `Location` 样例（合成）：`location = "https://app.example.com@evil.test/"` → `urlsplit` 提取 `hostname` 为 `evil.test`，命中外部跳转；`location = "//evil.test/path"` → 补成 `https://evil.test/path` 提取 `evil.test`；`location = "/dashboard"` → 返回 `None, 'relative_or_nonhttp'`，正常站内相对跳转不告警。

离线运行结果预期：对正常基线内流量输出为空、进程退出码 0；对上面对应手喂 JSONL 文件时每个异常行输出一行 JSON，退出码仍为 0（Python 正常结束）。

## 失败或空结果判据

- 输出恒为空（脚本跑通但一条异常都没有）：
  1. 先自查解析器：构造 3 条合成测试行（一条正常 Host，一条 `Location: //evil.test/`，一条 `X-Forwarded-Host: evil.test`）喂给一个临时 JSONL 文件跑脚本；若合成异常能报出、正式日志全空，再怀疑字段名不匹配——把 JSON 第 1 行的 `list(r.keys())` 打出来，确认 `location` 是否实际叫 `sent_http_location` 或嵌套在 `response.headers.location` 下（嵌套 JSON 需先用 `jq` 或转换层拍平再喂脚本）。
  2. 确认日志里是否记录了 `status` 为字符串（如 `"302"`）：脚本里已做 `int(r.get('status') or 0)` 兼容字符串数字。
- Nginx `log_format` 字段取值为 `-`：`-` 在日志中表示空值，Python 脚本里 `r.get('x_forwarded_host')` 得到字符串 `'-'`，`'-'` 会被当成非允许域名而**大量误报**！因此在 JSON 导出后解析或 Python 前处理中要把字符串 `'-'` 视为空：`if xfh == '-': xfh = ''`（同理 `hh` 为 `'-'` 时跳过 Host 非空判断）。脚本为清晰起见保持主逻辑，工程化部署时务必加上这行空值归一。
- KQL 语法报错 `Failed to resolve table or column expression`：表名 `WebAccessLogs` 或列名 `http_host`/`status`/`location` 在你的工作区里不存在——在 SIEM 里先执行 `WebAccessLogs | getschema`（或 `search * | limit 1`）拿实际列名映射；`UrlDecode` 函数名在部分旧版 KQL 中写作 `urldecode()`，大小写不敏感但部分自定义算子版本差异以 `help` 为准。
- Sigma `sigma convert` 报字段未映射或 `status`/`location` 字段转换异常：Sigma 抽象字段 `status`/`location`/`host` 并不是所有后端 taxonomy 默认名——在目标后端日志里检查映射后的字段名（如 ECS `http.response.status_code`、`http.request.headers.host` 或 `url.domain`），用 pySigma 字段映射管道或在 YAML 中改成目标索引真实字段名（语法与字段映射说明见 [Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md)）。

## 对应事件与日志字段

- **代理访问日志核心字段**（字段名按具体采集器映射）：
  - 请求侧主机与转发头：`Host` / `http_host` / `http.request.headers.host`、`X-Forwarded-Host` / `http_x_forwarded_host`、`Forwarded`（RFC 7239 语法，含 `host=` 参数）、`X-Forwarded-Proto`（协议被篡改可导致生成 http:// 链接而非跳外域，但常与 Host 投毒同查）、`request_uri`（原始 URI 含 query）、`request_method`、`remote_addr`（直连来源 IP，边缘在公网时这是代理/LB IP，需配 `X-Forwarded-For` 第一段或 `real_ip` 模块后日志里的真实客户端 IP 字段）。
  - 响应侧字段：`status`（状态码，重定向集合 301/302/303/307/308）、`location` / `sent_http_location` / `response.headers.location`（响应跳转目标）、`upstream_http_location`（后端原始 Location）、`request_time`、`upstream_response_time`。
  - 关联与指纹字段：`referer`（重定向请求的 Referer 常来自带外部参数的页面或钓鱼页来源，正常用户直接点入时也可能为空或外部域，所以 Referer 外部域**不是**开放重定向判据，只作关联上下文）、`user_agent`、`request_id` / `trace_id` / `correlation_id`（与业务应用审计日志的 `request_id` 关联定位代码行）。
- **应用审计日志**：若应用层记录了业务事件（如 `redirect_decision` 或密码重置邮件生成），关注字段：`event_type`、`reset_url_host`（生成的重置链接主机名，比对是否等于规范域名）、`redirect_param_name`、`redirect_target_host`、`user_id`（合成占位 `<USER>`）与 `trace_id`。
- **安全事件与 `<EVENT_ID>`**：此类 Web 层检测通常映射到 SIEM 自定义告警事件或 Sysmon/Security 不适用（无固定 `<EVENT_ID>`）；如需在 SIEM 中关联 Windows 后端 IIS 日志，IIS W3C 日志字段名为 `cs-host`（请求 Host）、`cs-uri-query`（查询串，含重定向参数）、`sc-status`、`sc-substatus`、`cs(User-Agent)`、`cs(Referer)`，响应 `Location` 头需 IIS 自定义字段或反向代理记录补充。
- 日志文件与规则路径占位：`<LOG_PATH>`（原始/离线日志路径）、`<RULE_PATH>`（Sigma 规则或转换后查询文件路径）、`<EVENT_ID>`（映射到本地安全事件索引时的事件编号占位）。

## 误报与调优

- **SSO / OAuth / OIDC / 支付网关回跳**：登录后合法跳转到身份提供方（如 `login.microsoftonline.com` 或企业自建 IdP 域）或支付平台是正常业务。调优方式：按路径白名单 + 目标域白名单组合，例如「`/sso/callback`、`/oauth/redirect` 路径允许跳 `idp.example.com`」，而普通页面路径仍只允许本站域；`redirect_uri` 严格遵循 OAuth 注册回调地址精确匹配，不要在检测层放过任意子域通配。
- **多租户与自定义域名**：SaaS 客户自定义域名繁多时，静态域名列表维护爆炸。将「允许域名基线」改为 SIEM 域名资产表（或定期同步的 KV 表），并标记域名来源与生效日期；临时未登记域名先低危告警，24 小时内未认领再升级。
- **CDN / WAF 回源 Host 与 SNI 不一致**：某些回源配置下 `http_host` 与公网域名不同（如回源域名 `origin.example.net`），把回源专用域名加入代理层基线，但在「对公网直接暴露的 IP 端口」上禁止非允许 Host 访问。
- **健康检查与监控探针**：Kubernetes Ingress 默认后端探测、云 LB 健康检查常用 `127.0.0.1`、`localhost`、Pod IP 或自定义 `healthcheck` 头作为 Host。对特定健康检查 URI（如 `/healthz`）+ 内网探测来源网段做精确放行，不要因为放行健康检查而全局允许 `Host: localhost`（Host 头 SSRF/路由绕过常滥用 localhost）。
- **黑名单与 `contains` 绕过**：不要用字符串黑名单（`Location` 包含 `evil` 或不含 `example.com`）单独上线拦截规则，必须用解析后的 `url.domain` 与点号边界后缀匹配。发现新变形编码（双重 URL 编码、Unicode 全角斜杠、CRLF 注入 `%0d%0a` 响应拆分——`Location` 字段若出现 `%0d%0a` 或原始换行符说明可能发生了 HTTP 响应头拆分攻击，应立即升级告警）补充到规则测试集。

## 来源与许可

来源：项目补写，参考 OWASP Web Security Testing Guide（WSTG-CLNT-004 Client-side URL Redirect 与 WSTG-INPV Host 相关测试章节思路）、OWASP《Unvalidated Redirects and Forwards Cheat Sheet》（https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html ）、Nginx 官方文档 `ngx_http_log_module`（https://nginx.org/en/docs/http/ngx_http_log_module.html ）、Sigma Rules Specification v2.1.0（https://github.com/SigmaHQ/sigma-specification ，Public Domain）及本库 [Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md)、[../../Web检查卡/代理网关配置.md](../../Web检查卡/代理网关配置.md)。版本：WSTG 稳定版当前发布版（具体版本写卡时按库内原文核对）、Sigma v2.1.0、Nginx 1.24+/1.26+ 语法；取得时间 2026-12-24；许可：OWASP 材料 CC BY-SA 4.0、Sigma 规范 Public Domain、Nginx 文档遵循其官网许可，项目补写代码与说明部分 MIT；适用条件：仅在自有/授权环境采集日志与测试规则，KQL/Sigma 规则字段名须按目标索引映射，规则中的 `example.com` 必须替换为业务真实允许基线。

## 证据状态

证据状态：文档核对。脚本、KQL 与 Sigma 规则按文档语法编写并静态核对，未在真实 SIEM 或靶场运行，输出样例均为合成值。
