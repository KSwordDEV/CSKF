# ModSecurity/SecRule 与 CRS 规则工程

适用系统与版本：ModSecurity 2.9.x（Apache httpd 模块）与 libmodsecurity / ModSecurity 3.x（Nginx connector 等），OWASP Core Rule Set（CRS）3.3.x 与 4.x（具体差异分节标注）｜ 权限与前提：读取规则配置与审计/错误日志需主机只读权限（部分配置目录 root 可读）；配置语法检查命令（`apachectl -t`、`nginx -t`）不修改运行配置但需权限读取全部 Include 文件；`curl` 测试只打本地或自有隔离测试环境 `<TEST_BASE_URL>`，不经审批不直接打生产 WAF 拦截策略 ｜ 完整命令：见下文「完整命令」（配置语法检查、ModSecurity 告警日志统计 Python 脚本、`curl` 正负向触发测试、SecRule/排除规则与 CRS 配置模板）｜ 预期输出或字段样例：语法检查 `Syntax OK` / `nginx: configuration file ... test is successful`；ModSecurity 告警文本含 `[id "942100"]`、`[msg "..."]`、`[severity "2"]`、`[unique_id "..."]`、`[uri "..."]`；`DetectionOnly` 下业务 HTTP 状态码保持原样（如 200）而阻断模式（`SecRuleEngine On` 且达阈值）返回配置的状态码（常见 403）｜ 失败或空结果判据：规则文件 `Include` 顺序错误导致 `crs-setup.conf` 未加载、`crs-setup.conf.example` 未改名为 `crs-setup.conf` 导致默认配置未生效、`SecRuleEngine DetectionOnly` 只告警不拦截、`SecRequestBodyAccess Off` 或 JSON 解析器未开启导致 `REQUEST_BODY` 不可见、请求体超限 `ProcessPartial` 只检前段（见下文）｜ 对应事件与日志字段：ModSecurity 审计日志与 Apache/Nginx 错误日志字段（`id`、`rev`、`msg`、`data`、`severity`、`ver`、`tag`、`hostname`、`uri`、`unique_id`、状态码与评分变量 `tx.inbound_anomaly_score`）；上游访问日志 `unique_id` 关联（Nginx `$request_id` 与 ModSecurity `unique_id` 不是同一个值，需显式配置映射，见下文）；日志路径 `<LOG_PATH>`、规则路径 `<RULE_PATH>`、事件占位 `<EVENT_ID>`（无固定 Windows 事件号）｜ 来源与许可：ModSecurity Reference Manual 与官方推荐配置、OWASP CRS 官方文档与 `crs-setup.conf.example`、Nginx/Apache 文档，取得时间 2026-12-24；ModSecurity 源码 Apache-2.0、CRS Apache-2.0，项目补写说明与规则模板 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AUDIT-04`。本目录配套材料：[Sigma规则结构.md](Sigma规则结构.md)、[误报调优.md](误报调优.md)、[规则回归.md](规则回归.md)、[正常行为对照.md](正常行为对照.md)、[覆盖矩阵.md](覆盖矩阵.md)；库内 WAF/CRS 机制综述见 [../../../Web安全/WAF与CRS/README.md](../../../Web安全/WAF与CRS/README.md)。

## 适用系统与版本

- **引擎分支差异**（先看自己用的是哪一种，配置与参数支持度不同）：
  - **ModSecurity 2.9.x**：Apache `mod_security2` 模块（源码 C 模块），`ctl:` 运行时控制动作、`SecAuditLogFormat JSON` 与 `SecAuditLogParts` 传统字母支持完整。
  - **libmodsecurity / ModSecurity 3.x**：独立 C++ 库（常用于 Nginx 经 ModSecurity-nginx connector 挂载，或 Envoy/Istio 通过自定义 connector），**不支持 Apache 专用配置项或部分 `ctl:` 动作**（例如部分 `ctl:ruleRemoveTargetById` 子参数、某些 `SecAuditLogParts` 字母在 v3 中忽略或行为不同），日志格式支持 `SecAuditLogFormat JSON`（JSON 结构字段与 2.9 不完全相同）或原生格式。部署规则前以目标引擎的参考手册与实测结果为准。
- **CRS 版本差异**：
  - **CRS 3.3.x**（稳定维护线）：配置文件 `crs-setup.conf`（由 `crs-setup.conf.example` 复制生成），规则文件 `rules/REQUEST-*.conf`、`rules/RESPONSE-*.conf`（按文件名前缀编号加载，例如 `REQUEST-901-INITIALIZATION.conf` 初始化评分变量，`REQUEST-920-PROTOCOL-ENFORCEMENT.conf` 协议异常，`REQUEST-932-APPLICATION-ATTACK-RCE.conf` RCE，`REQUEST-942-APPLICATION-ATTACK-SQLI.conf` SQLi，`RESPONSE-950-...` 出站泄露检测，阻断评分规则在 `REQUEST-949-BLOCKING-EVALUATION.conf`）。
  - **CRS 4.x**：同样用 `crs-setup.conf`（4.x 的配置说明和可选参数以包内版本为准），新增 `plugins/` 目录加载顺序机制（官方规则集中插件 `*-config.conf` 在主体规则前加载，`*-before.conf`/`*-after.conf` 分别在主体规则前后加载，具体由主配置中的 `Include` 路径指定）；部分配置项与规则命名空间在 3.3→4.0 有调整（如部分排除写法的推荐形式与早期阻断/打分参数），升级时不能只改包目录而沿用旧版注释示例。
- 规则命中与最终处置是两个概念：CRS 默认是**异常评分（Anomaly Scoring）协作检测模式**——单条业务规则命中后累加 `tx.inbound_anomaly_score` 等评分变量并记消息，到达阈值后才由阻断评估规则（如入站阻断规则 `949110`，出站阻断规则常见为 `RESPONSE-959-PASS-BLOCKING.conf` 中的规则，写卡按本机版本核对 ID）执行拦截动作。**日志里看到某条 94xxxx 规则命中，HTTP 状态码仍可能是 200**——可能它只加了几分未达阈值，也可能当前处于 `DetectionOnly` 模式。分析告警必须看「命中的规则列表 + 累计异常分 + 阻断规则是否触发 + `SecRuleEngine` 模式」四件套。

## 权限与前提

- 只读与变更边界：本卡的 `apachectl -t`/`httpd -t`/`nginx -t` 是配置语法检查（只读测试文件）；`curl` 命令只请求 `<TEST_BASE_URL>` 指定的**本机回环或隔离测试环境**（如 `http://127.0.0.1:8080` 上自己搭建的靶站），严禁用这些触发测试串去扫第三方站点。修改 `SecRuleEngine`、规则阈值或排除项属于生产变更，需在维护窗口经审核执行并用下面第 4 节做回归。
- 加载顺序前提（CRS 部署最常见的踩坑点）：
  1. 先加载 ModSecurity 引擎核心配置 `modsecurity.conf`；
  2. 再加载 **CRS 配置 `crs-setup.conf`**（它必须在使用 `tx.*` 变量与引擎初始化规则前加载，且主服务器/虚拟主机配置里只能正确加载一次——重复 Include 会报 rule id 重复错误）；
  3. 然后才 `Include` CRS `rules/*.conf`（若用自定义早期排除文件如 `modsecurity_exclusions.conf` 配合 `phase:1` 的 `ctl:` 排除，放在 CRS 规则之前或初始化之后紧邻位置，顺序经 `apachectl -t` 验证——`phase:1` 规则本身只要先于 `phase:2` 执行即可生效，但放在 CRS Include 之前是官方推荐习惯，确保不会被后续动作干扰）；
  4. 虚拟主机局部覆盖：Apache 可在 `<VirtualHost>` 内单独 `SecRuleEngine On`，**`SecRuleRemoveById` 在 vhost 上下文中的继承行为有版本差异**（在 vhost 里执行 `SecRuleRemoveById` 是否继承主服务器规则集存在已知行为差异），跨虚拟主机统一排除优先用明确的 `SecRule ... "phase:1,...,ctl:ruleRemoveTargetById=..."` 或按官方文档测试确认。
- 请求体可见性前提：
  - `SecRequestBodyAccess On`（请求体检查总开关）；
  - `SecRequestBodyLimit` 与 `SecRequestBodyLimitAction`：请求体超过 `SecRequestBodyLimit` 时，若 `SecRequestBodyLimitAction` 为 `ProcessPartial`（只处理已接收的前一部分），规则引擎**只看截断的前段 body** 并在引擎日志留下 `request body ... partial` 警告——攻击者可把 payload 填充到截断点之后绕过检查。若业务允许较大文件上传，需合理调整上限并对上传路径用 `SecRequestBodyLimitAction Reject` 或专门大小策略，同时检查超限日志。
  - JSON body：ModSecurity 识别 `Content-Type: application/json` 时会启用 JSON 请求体解析器，把 JSON 字段解析进 `ARGS`（`ARGS:字段名`）或 `ARGS_NAMES`（JSON 嵌套对象的键）；如果客户端把 `Content-Type` 伪造成 `text/plain` 或 `application/x-www-form-urlencoded`，JSON 解析器不会按 JSON 解析，`ARGS` 里拿不到解析后的 JSON 字段（只能靠 `REQUEST_BODY` 原始文本或后端 `@detectSQLi` 等正则匹配）——用 `@rx` 扫 `REQUEST_BODY` 兜底与后端强制 `Content-Type` 白名单配合。

## 完整命令

### 1. 配置语法检查与版本核对（只读）

在对应 Linux 服务器或本地同版本镜像中执行（命令只读取配置不 reload 服务；Windows Apache 见下方替代写法）：

```bash
# 1) 查看 Apache httpd 版本与已加载的 MPM/模块（确认 mod_security2 是否加载）
apachectl -M 2>&1 | grep -iE 'security|mpm' || httpd -M 2>&1 | grep -iE 'security|mpm'

# 2) Apache 配置语法检查（含所有 Include 的 ModSecurity 规则与 CRS 文件；只检查不生效）
apachectl configtest
# 等价别名：apachectl -t

# 3) Nginx + libmodsecurity 语法检查（-t 只测试配置并退出，不重启 worker；若连接外部模块路径需权限）
nginx -t

# 4) 打印当前 CRS 版本标记行（规则包版本在 crs-setup.conf 或 CRS 目录的 CHANGES / README / ver 文件中；常见 crs-setup.conf 里 tx.crs_setup_version 变量）
grep -RniE 'crs_setup_version|version.*OWASP_CRS|Core Rule Set.*[34]\.' /etc/modsecurity /etc/nginx/modsec /usr/share/modsecurity-crs 2>/dev/null | head -n 30
```

参数就地说明：`apachectl -M` 列出解析配置后的已加载模块（`security2_module` 存在说明模块已加载，但**不代表 `SecRuleEngine On`**——模块加载与引擎开关是两回事）；`apachectl configtest` 在报错时会给出出错的规则文件绝对路径和行号（如 `Syntax error on line ... of /etc/modsecurity/crs/rules/...conf: ...`），按行号读该文件即可定位；`grep` 路径按实际 CRS 安装目录替换（若路径不存在 grep 返回 2 或无输出，`2>/dev/null` 会隐藏路径错误，排查时先去掉 `2>/dev/null` 确认目录是否存在）。

### 2. ModSecurity 告警统计与误报归因脚本（解析通用文本告警格式）

ModSecurity 写入 Apache error log 或独立 debug/error 通道的标准文本消息都带统一的方括号键值标签（`[id "..."]`、`[msg "..."]`、`[uri "..."]`、`[unique_id "..."]`、`[severity "..."]`、`[data "..."]`），v2 与 v3 的这套标签一致，比解析 JSON audit 格式更稳定（JSON audit 结构在 2.9 与 3.x 差异大）。下面脚本只读 `<LOG_PATH>` 统计各规则 ID 命中次数、常见 URI 与对应 `unique_id` 样本，便于找出「误报集中在哪几条规则、哪个接口、哪些参数」：

保存为 `modsec_top.py`，运行：`python modsec_top.py <LOG_PATH>`

```python
import collections
import json
import re
import sys

LOG_PATH = sys.argv[1]
# 直接匹配 [id "..."] 等固定标签（同时兼容双引号与单引号包裹），避免整段标签贪婪匹配跨字段串扰
ID_FALLBACK = re.compile(r'\[id\s+["\']([^"\']+)["\']\]')
URI_FALLBACK = re.compile(r'\[uri\s+["\']([^"\']*)["\']\]')
UID_FALLBACK = re.compile(r'\[unique_id\s+["\']([^"\']+)["\']\]')
MSG_FALLBACK = re.compile(r'\[msg\s+["\']([^"\']*)["\']\]')

per_rule = collections.Counter()
rule_uris = collections.defaultdict(collections.Counter)
rule_msgs = {}
samples = collections.defaultdict(list)
total_msgs = 0

with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
    for line in f:
        if 'ModSecurity:' not in line and 'modsecurity' not in line.lower():
            continue
        m_id = ID_FALLBACK.search(line)
        if not m_id:
            continue
        total_msgs += 1
        rid = m_id.group(1)
        m_uri = URI_FALLBACK.search(line)
        m_uid = UID_FALLBACK.search(line)
        m_msg = MSG_FALLBACK.search(line)
        uri = m_uri.group(1) if m_uri else '<NO_URI>'
        # uri 可能带 query 参数值（含敏感参数或长 payload），统计时只取 ? 前路径做聚合键
        uri_path = uri.split('?', 1)[0]
        per_rule[rid] += 1
        rule_uris[rid][uri_path] += 1
        if m_msg and rid not in rule_msgs:
            rule_msgs[rid] = m_msg.group(1)[:120]
        if len(samples[rid]) < 3 and m_uid:
            samples[rid].append(m_uid.group(1))

print(json.dumps({
    'total_rule_messages': total_msgs,
    'top_rules': [
        {
            'rule_id': rid,
            'hits': cnt,
            'sample_msg': rule_msgs.get(rid, ''),
            'top_uri_paths': [{'uri': u, 'count': c} for u, c in rule_uris[rid].most_common(5)],
            'unique_id_samples': samples[rid]
        }
        for rid, cnt in per_rule.most_common(25)
    ]
}, ensure_ascii=False, indent=2))
print('提示：unique_id_samples 可用于到审计日志（SecAuditLogType Concurrent/Serial）按 unique_id 检索完整请求头/参数段，核对具体命中字段（ARGS:参数名）与 data 内容。', file=sys.stderr)
```

参数就地说明：正则 `[id "..."]` 匹配的是标签而非数值本身，若日志里同一行有多个 ModSecurity 标签（同一请求命中多条规则，v2 会把多条规则合并在一个 `[...]` 日志条目的多行描述里或拆成多行写 error log——**常见情况是 Apache error log 每个规则命中单独一条 `[...] ModSecurity: ...` 记录，但有时整段多行输出**），本脚本按「行」匹配；若某条多行日志的第一行含 `ModSecurity:` 而 `[id]` 在第 2 行导致漏计，先用 `grep -c '\[id "' "<LOG_PATH>"` 看真实 `[id` 总数与本脚本 `total_rule_messages` 差多少：若差值大，把文件先按 `[unique_id` 合并成块再跑或改用按行匹配 `[id "`（去掉 `ModSecurity:` 行过滤条件即可兼容多行换行格式——把 `if 'ModSecurity:' not in line ...: continue` 那两行删掉就能统计所有行里的 `[id]`，推荐遇到换行格式时删掉该过滤）。脚本刻意只输出 URI 的 `?` 前路径，避免把 query 里的真实用户输入或攻击样本数据刷到屏幕/工单里。

### 3. 本地/隔离测试环境的正向与负向验证（`curl`）

仅在已获授权、明确指向本机回环或隔离测试环境的 `<TEST_BASE_URL>`（例如本地容器映射端口 `http://127.0.0.1:8080`）上执行；以下触发串是公开的 WAF 自检测试形态，不会对目标造成数据破坏（目标为自建空测试 vhost）：

```bash
# 设置测试目标基地址（本机或隔离测试环境，禁止填未授权第三方域名）
BASE='http://127.0.0.1:8080'

# 0) 记录测试前审计/错误日志行数（测试后只看新增部分，避免把历史告警算进本次测试）
#    Linux: wc -l < /path/to/modsec_or_error.log   （路径占位 <LOG_PATH>）

# 1) 负向正常基线：正常首页与普通搜索参数（期望正常业务状态码，规则命中数为 0 或异常分低于阈值）
curl -sS -o /dev/null -w 'normal_status=%{http_code}\n' "${BASE}/index.html"
curl -sS -o /dev/null -w 'normal_query_status=%{http_code}\n' --get --data-urlencode 'q=hello world' "${BASE}/index.html"

# 2) 正向测试 A：已知扫描器 User-Agent（CRS 913100 类规则常检测扫描器 UA，PL1 启用时命中）
curl -sS -o /dev/null -w 'scanner_ua_status=%{http_code}\n' -A 'Nikto/2.1.6' "${BASE}/"

# 3) 正向测试 B：经典 SQLi 探针字符串（测试 libinjection / SQLi 规则是否可见并累加异常分；参数名用 q）
#    使用 --data-urlencode 让 curl 正确 URL 编码引号和空格，模拟真实客户端编码后的请求
curl -sS -o /dev/null -w 'sqli_probe_status=%{http_code}\n' --get --data-urlencode "q=' OR '1'='1" "${BASE}/index.html"

# 4) 出站/响应方向（可选，视自建靶站是否会反射参数到 HTML）：普通反射测试串观察出站规则（不用于绕过第三方）
curl -sS -o /dev/null -w 'xss_probe_status=%{http_code}\n' --get --data-urlencode 'q=<script>alert(1)</script>' "${BASE}/index.html"
```

参数就地说明：`--get --data-urlencode '...'` 让 curl 把参数 URL 编码后拼到 query 上（`'` 编码为 `%27`，空格为 `+` 或 `%20`），测试的是**经过 URL 解码阶段**的规则匹配；若直接手工写未编码的引号 URL 可能触发 HTTP 协议非法字符拒绝而非 WAF 规则本身，干扰结论。状态码判读：
- `SecRuleEngine DetectionOnly`：即使正向触发命中了规则，`sqli_probe_status` 仍返回后端应用原状态码（如 `200`）——**这是检测模式正常行为，不是规则没生效**，必须去查新增日志的 `[id "..."]` 确认命中！
- `SecRuleEngine On` 且异常分达阈值：阻断规则返回配置的状态码（CRS 默认常配 `deny`/`block` 对应 403，或由 `SecRule ... block` 与服务器 ErrorDocument 决定）——若仍返回 `200`，按顺序排查：(a) 请求是否根本没经过 ModSecurity（Nginx 该 location 有独立配置或回源绕过了 WAF）；(b) 引擎模式是 `DetectionOnly`；(c) 规则只加了几分未达 `inbound_anomaly_score_threshold`；(d) 异常分累积后阻断规则所在 `phase` 是否被提前 `pass`/`allow` 跳过（自定义规则里误写 `allow` 会直接终止后续阶段规则处理！）。

## 规则语法与阶段结构（SecRule 编写规范）

### 1. 基本结构与阶段（phase）

`SecRule VARIABLES "@OPERATOR" "ACTIONS"` 三段式：第一个参数指定匹配哪些变量，第二个参数指定用什么操作符判定（可带转换函数），第三个参数是动作列表。

```apache
# 自定义规则示例 1（放在自有规则文件 <RULE_PATH> 中，ID 避开官方 CRS 保留区间）：
# 检测管理后台接口请求体里异常出现的明文调试开关字段（仅为说明语法的示例规则，生产按真实需求改）
SecRule REQUEST_URI "@beginsWith" "/api/admin/" \
    "id:100001,\
    phase:2,\
    block,\
    msg:'Admin endpoint received unexpected debug flag',\
    log,auditlog,\
    severity:'WARNING',\
    tag:'custom/debug-flag',\
    tag:'paranoia-level/1',\
    chain"
    SecRule ARGS_NAMES "@streq" "debug_internal_flag" \
        "t:lowercase,\
        setvar:'tx.inbound_anomaly_score=+3'"

# 自定义规则示例 2（协议头异常：只针对明确禁止出现某自定义头的外部入口）
SecRule REQUEST_HEADERS:Names "@contains" "x-internal-override" \
    "id:100002,phase:1,pass,nolog,setvar:'tx.test_header_present=1'"
```

参数就地说明：
- `phase:`（处理阶段）：1 = 请求头收完（请求行与请求头已就绪，请求体未读）；2 = 请求体收完（可访问 `ARGS_POST`/`REQUEST_BODY`）；3 = 响应头就绪；4 = 响应体收完；5 = 日志阶段（响应结束前最后写日志阶段，仅做记录不能改变响应内容阻断——在 phase 5 写 `deny` 不会返回 403！）。不显式写 `phase:` 时默认 phase 是 **2**（ModSecurity 默认 phase 2），导致明明只想在 phase 1 做的头检查被推迟到等客户端传完大 body 才跑。**所有规则显式写 `phase:`**。
- `id:`（唯一规则 ID，必填）：自定义规则 ID 应选不与 CRS 冲突的私有段（CRS 官方占用与私有范围见其文档，常见自建规则选 `1000000+` 或机构约定独立段，写前用 `grep -rn 'id:100001' <CRS目录>` 确认无重复——重复 ID 会导致启动报错或规则被覆盖）。
- 动作列表逗号分隔（续行用行尾 `\`，注意续行符后不能有空格）：
  - 非阻断动作：`log`（写错误/告警日志）、`auditlog`（写审计日志）、`nolog`/`noauditlog`（不写对应日志——纯计分中间步骤可用 `pass,nolog,auditlog` 或按需求组合）、`pass`（继续后续规则，不中断当前阶段）、`block`（采用默认阻断动作，由默认动作列表/评分策略决定）、`deny,status:403`（立即按 403 拒绝当前请求）、`redirect:'https://example.com/'`（重定向，URL 中的逗号需转义或用十六进制 `\,` 表示——**动作参数里含逗号必须写成 `\,`**，否则被当作新动作名导致语法错误）、`allow`（**放行并跳过该请求后续所有阶段剩余规则**——在自定义白名单里随手写 `allow` 会绕过 CRS 后续全部检查，普通白名单应该用 `ctl:ruleRemoveTargetById` 或精确 `pass` 而非 `allow`）。
  - 链式规则 `chain`：第一条规则的 `chain` 表示本条匹配后还要再看紧接的下一条 `SecRule`（链中后续规则**只写匹配条件与非冲突动作**，`id`、`msg`、`severity`、`log` 等放在链首规则上；阻断处置动作放在最后一条匹配成功后才执行，或放链首按语义核对——安全做法是把阻断相关动作放链首并确保链条件足够精确，实际部署前用测试样例验证）。上面的示例 1 只有链首匹配 URI、链尾匹配参数名，仅当两者同时满足才累加 `tx.inbound_anomaly_score` 3 分。
- 转换函数 `t:`（决定引擎用什么规范化后的文本去匹配）：例如 `t:none`（明确清掉前面链或默认继承的转换）、`t:lowercase`、`t:urlDecodeUni`（URL 解码，处理非 ASCII 双字节字符）、`t:htmlEntityDecode`（HTML 实体解码，用于 XSS 参数）、`t:base64Decode`（base64 解码，遇到非 base64 字符中断）与 `t:base64DecodeExt`（宽松 base64 解码）、`t:cmdLine`（类 Unix/Windows 命令行反混淆转换：去引号、去反斜杠、压缩空格等，用于 RCE 参数）。**转换函数顺序重要**：`t:urlDecodeUni,t:lowercase` 是先解码再转小写，反过来则编码里的 `%4E` 不会被转成小写 `%4e` 后重新识别的问题只是顺序细节之一，关键是先规范化编码再匹配特征。
- 操作符 `@`：`@rx`（PCRE 正则，匹配性能开销高于字面量，避免写无锚点灾难性回溯正则）、`@pm` / `@pmFromFile`（多模式快速子串匹配 / 从外部列表文件逐行读模式——词表大时用 `@pmFromFile` 比几十条 `@rx` 快得多）、`@streq`（完全相等）、`@contains`（包含）、`@beginsWith` / `@endsWith`、`@gt`/`@lt`/`@eq`（数值比较，用于评分阈值）、`@detectSQLi` / `@detectXSS`（libinjection 语义识别，减少纯正则绕过；也依赖正确 URL 解码与编码上下文）、`@ipMatch`（IP/CIDR 匹配来源网段，如 `@ipMatch 127.0.0.1,192.0.2.0/24`）。

### 2. CRS 启用与评分/白名单配置片段（模板参考，按版本核对）

以下是配置结构示例，具体指令名与默认值以本机 CRS 版本自带的 `crs-setup.conf.example` 注释为准：

```apache
# 主配置加载顺序示例（路径 <MODSEC_CONF_DIR> 按实际部署目录替换）
Include <MODSEC_CONF_DIR>/modsecurity.conf
# 必须先把 crs-setup.conf.example 复制为 crs-setup.conf（文件名不带 .example 才生效）
Include <MODSEC_CONF_DIR>/crs/crs-setup.conf
# 自定义早期排除规则文件（建议在 CRS rules 之前 Include）
Include <MODSEC_CONF_DIR>/custom/exclusions.conf
# 加载 CRS 主规则文件
Include <MODSEC_CONF_DIR>/crs/rules/*.conf
# 自定义后置规则文件（可选）
Include <MODSEC_CONF_DIR>/custom/after-crs.conf
```

在 `crs-setup.conf`（或对应自定义配置）中核对的核心项：

```apache
# 1) 引擎模式：初期部署用 DetectionOnly 观察误报；调优完成且回归通过后切 On
SecRuleEngine DetectionOnly

# 2) 异常评分阈值（默认常见值 inbound=5, outbound=4；不同业务误报基线不同，修改用 setvar 赋值而非改 CRS 原文件）
SecAction "id:900110,phase:1,pass,nolog,setvar:tx.inbound_anomaly_score_threshold=5"
# 注：900110 为 crs-setup.conf.example 中该配置项常见默认 id（若你直接取消注释原配置，就不要另起重复 id 的 SecAction！
#     修改阈值请直接改 crs-setup.conf 内原有那条规则的数值，不要复制新增一条同 id 规则导致启动报 duplicate rule id）。

# 3) 偏执级别 PL（paranoia_level）：PL1 为默认常见值；executing_paranoia_level 控制按哪个 PL 执行规则（跳级执行依赖具体配置）
#    同样直接编辑 crs-setup.conf 中 id:900000 那一行的数值，不另增重复 id 规则。

# 4) 早期阻断开关（early blocking）：CRS 3.3+/4.x 支持 tx.early_blocking=1 让已达阈值的请求在 phase 1/请求体未收完前提前拒绝，降低慢 POST 资源消耗；开启前确认对需先鉴权的业务无影响
```

参数就地说明：上面特意注释强调 `900110`/`900000` **不要另起重复 ID**——CRS 的 ID 是全局唯一的，直接复制 `SecAction "id:900110..."` 粘贴两遍（或一边取消 `crs-setup.conf` 注释一边又自定义一条同 ID 规则）会在 `apachectl -t` 时报 `ModSecurity: Found another rule with the same id` 导致服务起不来。阈值配置块去掉行首 `#` 取消注释即可启用，修改只改原有那一条内的数字。评分变量 `tx.critical_anomaly_score` 等默认值（常见 `critical=5, error=4, warning=3, notice=2`）以 `crs-setup.conf` 中实际 `setvar:tx.*` 行为准；例如一条 `severity:'CRITICAL'`（数值 `2`）的 SQLi 规则命中默认加 5 分达到 `inbound_anomaly_score_threshold=5`，在 `SecRuleEngine On` 下就会触发入站阻断规则。

### 3. 精确排除与白名单规则（替代粗暴全局关闭）

```apache
# 放在自定义早期排除文件（phase:1 执行，在 phase:2 的 ARGS/REQUEST_BODY 检查前生效）
# 场景：仅 /api/v1/articles/preview 富文本预览接口的正文参数 body_html 会合法包含 HTML 标签，被 XSS 规则误报。
# 只对这个 URI 的这个参数排除指定规则 ID（如 <RULE_ID> 换成误报日志里实际查到的具体规则 ID），其他接口/参数继续受保护。

# 写法 A：Apache ModSecurity 2.9（ctl:ruleRemoveTargetById 运行时动作；注意只在 2.9 验证通过后使用）
SecRule REQUEST_URI "@beginsWith" "/api/v1/articles/preview" \
    "id:1000100,phase:1,pass,nolog,ctl:ruleRemoveTargetById=<RULE_ID>;ARGS:body_html"

# 写法 B：启动时静态移除/改目标（跨引擎相对通用，但无 URI 条件，作用域是全局该规则的某参数）——慎用，优先用写法 A 限定路径
# SecRuleUpdateTargetById <RULE_ID> "!ARGS:body_html"   （注意 SecRuleUpdateTargetById 带 ! 是“额外从目标列表排除”语义，语法以引擎手册为准）

# 写法 C：确需整条规则在某测试路径关闭（例如此处按 C 写法仅限已获批准的范围，并写明复核日期）
# 不要写成 SecRuleRemoveById <RULE_ID> 全局裸删——全局裸删会把 /login、/search 等所有接口的同类型防护一起关掉。
```

参数就地说明：`ctl:ruleRemoveTargetById=<RULE_ID>;ARGS:body_html` 中的分号 `;` 分隔规则 ID 与被移除的目标（target）参数名；`ARGS:body_html` 只从这条规则的匹配列表里拿掉 `body_html` 这一个参数，`ARGS` 里的其他参数照样检查！这比 `SecRuleRemoveById`（全局彻底删规则）安全得多。`ctl:` 前缀表示 `ctrl` 控制动作，**必须在 phase:1 执行**（若写成 `phase:2` 就会和同样 phase 2 的业务规则按规则文件加载先后顺序竞争——若排除规则在规则文件后面 Include 就太晚，目标参数已经被检查了），且 libmodsecurity（v3）部分版本对 `ctl:ruleRemoveTargetById` 的支持不完整：若你的 v3 引擎不支持该 `ctl:` 形式（看启动错误日志是否报 `unknown action` 或无效参数），回退使用按请求路径精确匹配的 `SecRule` 自定义放行规则（`phase:1` 用 `pass` 不能跳过同 phase 2 规则——v3 不支持 `ctl` 时要在规则层把该接口的路径排除条件加到自定义前置规则或升级引擎支持版本，具体用隔离测试确认排除确实生效！）。

## 对应事件与日志字段

### 1. 日志文件与记录字段

- **错误/告警日志**（Apache 默认 `<APACHE_LOG_DIR>/error.log` 或 ErrorLog 指定文件；Nginx 为对应 `error_log` 文件，ModSecurity v3 消息也写入 Nginx error log）：路径统一占位 `<LOG_PATH>`。典型 ModSecurity 消息内含标签：
  - `[id "<RULE_ID>"]`（规则 ID，如合成示例 `942100`）
  - `[rev "<REV>"]`（规则版本修订号）、`[ver "OWASP_CRS/<VER>"]`（CRS 版本字符串——靠它确认线上跑的是 3.3.x 还是 4.x，不靠猜目录名！）
  - `[msg "<描述>"]`（规则可读说明，如 Synthetic example: SQL Injection Attack Detected via libinjection）、`[data "<命中的具体片段>"]`（触发匹配的数据片段——**注意 `data` 字段常包含攻击者 payload 或用户提交的内容片段，转发到 SIEM 时要确认字段长度与敏感信息过滤，不要把完整 cookie/密码写入 `data`**）、`[severity "<数字>"]`（ModSecurity 数字严重级别：`0` EMERGENCY、`1` ALERT、`2` CRITICAL、`3` ERROR、`4` WARNING、`5` NOTICE、`6` INFO、`7` DEBUG——`severity` 越小越严重，`2` 是 CRITICAL，不是“2 级低危”！）
  - `[tag "<标签>"]`（多个 tag 会有多个 `[tag ...]` 段，如 `application-multi`、`language-multi`、`platform-multi`、`attack-sqli`、`paranoia-level/1`、`OWASP_CRS` 等——按 `attack-*` 标签聚合攻击类型、`paranoia-level/N` 标签看偏执级别来源）
  - `[hostname "<HOSTNAME>"]`、`[uri "<URI>"]`（请求 URI，含 query）、`[unique_id "<UNIQUE_ID>"]`（单次请求处理唯一 ID，用于去审计日志找完整请求/响应块）
- **审计日志（Audit Log）**：由 `SecAuditEngine On|RelevantOnly|Off` 控制（`RelevantOnly` 只记录被规则标记过有告警/特殊处理的事务，是常见生产选择）与 `SecAuditLogFormat Native|JSON` 控制。Native 格式按 `SecAuditLogParts` 字母分段（常用 `ABIJDEFHZ`：A 头、B 请求头、`I` 非文件表单字段（替代完整 `C` 请求体，避免记录上传文件二进制）、`J` 上传文件元数据、`D`/`E` 保留段（部分引擎不产生）、`F` 响应头、`H` 尾信息含动作与消息列表、`Z` 结束边界；`G` 响应体默认通常不记以免审计文件暴涨）。
  - JSON 审计格式（`SecAuditLogFormat JSON`）顶层含 `transaction`（时间、`unique_id`、客户端 IP 等，子字段名如 `client_ip`/`host_name` 或 `ip_address` 因 2.9/3.x 而异）与 `messages`（规则消息列表）、`request`/`response`（方法、URI、状态码等，字段名以本机一条实际 JSON 为准：`head -n 1 <AUDIT_LOG> | jq 'keys'` 与 `jq '.messages[0] | keys'` 查看真实结构——这一步写规则前必做）。
  - 审计日志级别信息字段：动作处置结果（如 `action`/`disruptive` 字段或文本中的 `Access denied with code 403 (phase 2)` vs `Warning` 或命中但 `pass`——文本开头直接写结果：`Access denied with code 403 (phase 2)` = 已拦截，`Warning.` 或规则描述无 Access denied = 仅告警未拦截）。**这是区分「命中被拦」和「只记不拦」最直接的判据**。
- **异常评分内部变量**（审计 H 尾段或 `logdata`/`setvar` 消息中可见）：`tx.inbound_anomaly_score`、`tx.outbound_anomaly_score`、`tx.anomaly_score_pl1`（分偏执级别得分）等；自定义调试规则若需要临时观察累计分，可在测试环境的 `SecAction` 中临时用 `setvar` 配合日志消息输出变量（如 `msg:'Inbound score %{tx.inbound_anomaly_score}'` 配 `phase:5,pass,auditlog`——只在测试环境临时加，勿在生产长期开启以免日志膨胀，且 phase 5 写 `nolog` 就不出错误日志，要 `log,auditlog` 才写错误/审计日志）。
- **事件编号与路径占位**：ModSecurity 本身不写 Windows 事件日志 `<EVENT_ID>`（若运行环境是 Windows Apache，ModSecurity 告警进 Apache `error.log` 文本文件，Windows Application 日志只记 Apache 服务启停等事件——所以 Windows 上采集 ModSecurity 用文件采集器读 `<LOG_PATH>`，不要去找 Windows Event Log 里不存在的 ModSecurity `<EVENT_ID>`）。若 SIEM 把解析出的告警映射到内部告警事件，用 `<EVENT_ID>` 作占位。

### 2. 误报分析与回归闭环（步骤 + 判据）

1. **取样本并定位命中字段**：对 Top 误报 `rule_id` 用 `unique_id_samples` 去审计日志检索该请求完整记录，确认规则实际匹配到的变量与参数（例如报错里 `[data "..." ]` 对应的匹配位置是 `ARGS:q` 还是 `REQUEST_HEADERS:User-Agent`）——**先搞清误报是因为业务数据长得像 payload，还是代理改写了头/编码**，不要看都不看直接加白。
2. **核对正常行为来源**：是前端富文本编辑器、报表 SQL 模板查询、合法 JSON 参数嵌套、WebSocket/SSE 握手头，还是 WAF 前面某层代理做了 URL 二次编码/大小写改写？参考本目录 [正常行为对照.md](正常行为对照.md) 与 [误报调优.md](误报调优.md) 记录样本形态。
3. **最小粒度排除**：优先用 `phase:1` 的 `ctl:ruleRemoveTargetById=<RULE_ID>;ARGS:<参数名>` 限定「特定路由 + 特定参数 + 特定规则 ID」；能收窄到具体参数名就不要排除整个 `ARGS`，能限定路径就不要全局排除该参数。若排除原因是**编码解析不一致**（如后端框架把某种编码当字符串、WAF 没解），考虑修正解析层配置或补对应转换函数，而不是直接关规则。
4. **离线/隔离回归测试（保存回归证据，区分证据状态）**：
   - 测试前用 `cp -a <RULE_PATH> <RULE_PATH>.bak-<YYYYMMDD>` 备份（备份放运维变更目录或 `work/`，不放规则 Include 目录里——避免 `.bak` 文件若被 `*.conf` 通配符误 Include 或残留污染，虽然 `*.conf` 不匹配 `.bak`，仍保持目录干净）。
   - 回归用例分三组写入测试清单（可做成 `curl` 批处理脚本存 `work/`）：
     * **A 组（误报原样本回放，必须不再误报）**：用误报日志里提取的正常业务请求形态（脱敏重建，参数结构相同、不含攻击 payload）重放，期望 HTTP 业务正常码（如 200/204），审计日志中该 `<RULE_ID>` 不再命中，且其他规则也未异常累加超阈值。
     * **B 组（同接口真实攻击载荷，必须仍被检出/拦截）**：对同一接口（例如富文本预览接口 `body_html` 里塞 XSS 属性 `onerror=...` 以外的脚本形态或换另一个被测参数如 `title` 带 `'<script>alert(1)</script>'`）测试——验证你只排除了 `body_html` 的某一条规则，**换了参数名 `title` 仍命中**、同参数其他未排除规则仍命中！如果排除后整个接口 XSS 全部不报警，说明排除写宽了（例如误用了 `ARGS` 而不是 `ARGS:body_html`），必须回退。
     * **C 组（通用安全冒烟基线，跨所有重点接口）**：跑固定的 10–20 个正常请求（登录、列表分页、普通搜索、上传合法图片）确认零误报，加 5–10 个标准安全测试探针确认 CRS 核心防护能力未退化。评分阈值（如从 5 调到 10）改动要额外测试「单条 CRITICAL 规则命中是否按预期拦截」——阈值改成 10 后单条 CRITICAL（5 分）只告警不拦截，这是**安全策略弱化的预期效果**，必须在变更说明里写清「现在需要两条 CRITICAL 才拦」，不能含糊写「拦截策略不变」。
   - 保存命令原文、执行时间、引擎与 CRS 版本、每条用例的 HTTP 状态码与对应 `unique_id` 和新增 `[id ...]` 日志到 `work/` 下的验证子目录；证据状态按实际执行环境标注：未跑写 `文档核对`，隔离环境实际跑了并留存原始输出才写 `靶场实测`。参考 [规则回归.md](规则回归.md)。

## 预期输出或字段样例

以下为合成样例（非真实运行输出）：

1. 配置语法检查预期（通过时）：
   - `apachectl configtest` 标准输出/错误输出末行：`Syntax OK`，退出码 `0`。
   - `nginx -t` 输出：`nginx: the configuration file <NGINX_CONF_PATH> syntax is ok` 与 `nginx: configuration file <NGINX_CONF_PATH> test is successful`，退出码 `0`。
2. ModSecurity 告警文本行合成样例（Apache/Nginx 错误日志内嵌格式示意）：
   ```text
   [Fri Dec 24 07:12:09.000000 2026] [:error] [pid <PID>:tid <TID>] [client 192.0.2.99:51234] ModSecurity: Access denied with code 403 (phase 2). Matched "Operator @detectSQLi returned 1." at ARGS:q. [file "<CRS_RULE_FILE>"] [line "123"] [id "942100"] [rev "1"] [msg "SQL Injection Attack Detected via libinjection"] [data "synthetic-payload-redacted"] [severity "2"] [ver "OWASP_CRS/4.x"] [tag "application-multi"] [tag "attack-sqli"] [tag "paranoia-level/1"] [hostname "test.invalid"] [uri "/index.html"] [unique_id "SYNTH-UNIQUE-ID-0001"] Apache-ErrorHandler
   ```
   - 判读：`Access denied with code 403 (phase 2)` 表示已阻断；若写 `ModSecurity: Warning. Matched ...` 或规则动作为 `pass` 则无拦截动作；`[id "942100"]` 对应入站 SQLi 检测规则（示例 ID），`[severity "2"]` 为 CRITICAL。
3. 脚本 `modsec_top.py` 对含 3 条 `id="942100"`、1 条 `id="913100"` 的合成日志运行预期输出（合成）：
   ```json
   {
     "total_rule_messages": 4,
     "top_rules": [
       {
         "rule_id": "942100",
         "hits": 3,
         "sample_msg": "SQL Injection Attack Detected via libinjection",
         "top_uri_paths": [{"uri": "/index.html", "count": 3}],
         "unique_id_samples": ["SYNTH-UNIQUE-ID-0001"]
       }
     ]
   }
   ```
   实际输出会按 Top 25 全部非空规则排序，`913100` 也会出现在 `top_rules` 数组第 2 项。
4. `curl` 状态码预期对照（指向本机测试 vhost `<TEST_BASE_URL>`）：
   - 负向正常基线（`index.html`、`q=hello world`）：期望 `normal_status=200`（或该测试站实际业务正常码），且对应测试时间窗内无新增规则命中告警。
   - `DetectionOnly` 模式下的正向探针：`scanner_ua_status=200`、`sqli_probe_status=200`（状态码不拦截属正常），但日志检索新增记录中分别出现 `[id "913100"]`（或本机 UA 检测规则实际 ID）与 SQLi 相关规则 `[id "94xxxx"]`，且审计日志记录异常分累计过程。
   - `SecRuleEngine On` 且达阈值：探针返回阻断状态码（如 `403`），日志行首为 `Access denied with code 403 (phase 2)`（若规则在 phase 1 阻断则写 `(phase 1)`，属正常阶段差异）。

## 失败或空结果判据

- `apachectl -t` / `nginx -t` 报非零退出码（`rc != 0`）：
  - `duplicate rule id` / `Found another rule with the same id`：自定义规则 ID 与 CRS 或本机另一条自定义规则冲突（常见于把 `crs-setup.conf` 原 `id:900000`/`900110` 规则复制了一份改参数而不是改原行），按报错行号定位后改唯一 ID 或合并回原行。
  - `unknown action: ctl` 或 `Error parsing actions`：引擎版本（常见于部分 libmodsecurity 3 构建）不支持当前写的 `ctl:` 子动作，或动作参数里英文逗号 `,` 未转义成 `\,` 把字符串切成了非法动作名——先检查 `msg`/`ctl` 参数里是否有未转义逗号。
  - `file crs-setup.conf not found`：`crs-setup.conf.example` 忘记复制为 `crs-setup.conf` 或 Include 路径不对。
- `modsec_top.py` 输出 `total_rule_messages: 0` 但确认发生过告警：
  - 日志文件路径 `<LOG_PATH>` 不对，或权限不足（`PermissionError` 会直接抛异常终止，不是空 JSON——若抛 `FileNotFoundError` 先核对路径；若进程正常结束且 stderr `lines` 为 0 说明读到了空文件）；
  - 日志是多行续行格式导致 `[id` 不在带 `ModSecurity:` 的首行——按上文参数说明删掉 `if 'ModSecurity:' not in line ...: continue` 过滤后重新统计，或直接执行 `grep -c '\[id ' "<LOG_PATH>"` 对比文件里 `[id` 总数，两者对得上说明日志格式已识别；
  - 自定义规则写了 `nolog`（且没写 `auditlog`）或全局 `SecRuleEngine Off`——`nolog` 会让规则命中完全不进错误日志；改 `SecRuleEngine Off` 连检测都不做，日志当然为空。先用 `apachectl -t -D DUMP_RUN_CFG` 或 grep 配置确认 `SecRuleEngine` 实际生效值（注意多虚拟主机/Location 局部覆盖会覆盖主配置值）。
- 正向测试返回 200 且日志也没有任何新增规则命中（连 `DetectionOnly` 模式都没记）：
  1. 请求没到 WAF（DNS/hosts 指到了别台机器、测试站直连了源站后端端口或 Nginx 该 `location` 配置了 `modsecurity off;` 关闭开关）——在测试环境查看 WAF 容器/进程的网络连接或临时检查请求是否出现在后端访问日志；
  2. `SecRequestBodyAccess Off` 或探针放在 `POST` body 但规则只匹配了 `ARGS_GET`（默认 `ARGS` 在 URL 编码 body 下同时含 GET/POST 参数，但在 multipart 或 JSON 特定 Content-Type 下解析目标不同）——核对 `ARGS_GET`/`ARGS_POST`/`ARGS` 目标变量选择；
  3. 客户端 curl 没走到 `phase:2`：例如探针参数放在 query 里却只配了 `phase:2` 且请求是超大流式上传被提前处理或未完成 body 就连接中断——普通小请求 query 探针应在 phase 2 正常检查到，查不到先看请求有没有被应用直接 404/301 早返（`301` 跳转若由 Web 服务器在 WAF 阶段前处理或 phase 1 规则放行跳转，后续 phase 2 不执行）。
- `SecRuleEngine On` 下单条 SQLi 探针只命中规则却没拦截（状态码仍 200）：看累计分是否未达 `tx.inbound_anomaly_score_threshold`（例如探针只触发了 3 分的 WARNING 级规则，或改阈值后 critical 加的分不足阈值），或探针返回 `pass` 且该自定义规则只加了 `tx.test_header_present` 而没加 `tx.inbound_anomaly_score`（见本文自定义示例 2 只写 `tx.test_header_present` 用于演示，不会直接引起阻断）——确认自定义规则是否写对累加变量 `tx.inbound_anomaly_score`。
- 出站响应阶段误报为空但响应体明明含特征：检查 `SecResponseBodyAccess On` 是否开启、`SecResponseBodyMimeType` 列表里是否包含后端响应的 `Content-Type`（默认只检查 `text/plain`、`text/html` 等少数 MIME 类型，`application/json` 或自定义 MIME 不在列表里时响应体规则不会检查响应内容！）——这一点在排查「响应泄露检测规则不命中」时最常见。

## 来源与许可

来源：项目补写，参考 ModSecurity 官方文档（Reference Manual `SecRule`、`SecRuleEngine`、`SecAuditLogParts`、`SecRequestBodyLimitAction` 与 `modsecurity.conf-recommended` 配置示例，https://github.com/owasp-modsecurity/ModSecurity/wiki/Reference-Manual-(2.x) 与 https://www.modsecurity.org/ ）、OWASP Core Rule Set 官方仓库与文档（CRS 3.3 / 4.x 的 `crs-setup.conf.example`、`REQUEST-901-INITIALIZATION.conf`、`REQUEST-949-BLOCKING-EVALUATION.conf` 与排除指南 Exclusion Packaging 说明，https://coreruleset.org/ 与 https://github.com/coreruleset/coreruleset ，Apache-2.0 许可）、Apache httpd 官方文档（`apachectl`/`httpd -t`）与 Nginx 官方文档（`nginx -t`、error_log）及库内 [误报调优.md](误报调优.md)、[规则回归.md](规则回归.md)、[../../../Web安全/WAF与CRS/README.md](../../../Web安全/WAF与CRS/README.md)。版本：ModSecurity 2.9.x / libmodsecurity 3.x、CRS 3.3.x 与 4.x（具体规则 ID 如 `949110`、配置变量名在不同小版本可能有微调，上线以本机 CRS 包内规则文件实际 ID 与注释核对）；取得时间 2026-12-24；许可：ModSecurity 与 OWASP CRS 均为 Apache License 2.0（本卡仅参考指令结构、配置变量名与公开测试概念进行原创补写，未整段复制上游配置原文），Apache-2.0，项目补写脚本与说明 MIT；适用条件：仅对自有或经书面授权的环境执行配置测试与探针验证，`curl` 测试命令只指向本机回环或隔离靶站，修改阈值/白名单须经变更审批与回归验证。

## 证据状态

证据状态：文档核对。SecRule 模板、统计脚本与 `curl` 验证命令按官方文档语法静态核对，未在本机部署 ModSecurity/CRS 或运行规则引擎实测；所有 rule ID 示例中自定义 ID（100001/100002/1000100）均为示意占位，日志片段与 URI 均为合成值。
