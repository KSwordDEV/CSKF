# 竞态与单包/HTTP/2 多路复用异常观测

适用系统与版本：支持 HTTP/2 的反向代理（Nginx 1.25+ HTTP/2 模块、Envoy、Traefik、HAProxy 2.x、云 ALB/网关）与业务应用审计/交易日志；离线 Python 3.10+ 统计分析 `<LOG_PATH>` ｜ 权限与前提：能读取反向代理访问日志与应用业务审计日志，且两者时钟同步（NTP/chrony 偏差建议 < 50 ms，时间戳精度毫秒级）；需应用侧提供或映射账户伪匿名 ID 与请求唯一 ID；默认只读离线分析，主动并发验证只在隔离授权环境进行 ｜ 完整命令：见下文「完整命令」（Nginx JSON 日志字段参考、离线 Python 并发窗口与状态机分析脚本、KQL 滑动窗口查询方向）｜ 预期输出或字段样例：`connection_id`、`http2_stream_id`（奇数递增）、`request_start_ms`、`duration_ms`、`method`、`route`、`user_hash`、`idempotency_key_hash`、`body_hash`、`status`、`biz_result`（见下文合成样例）｜ 失败或空结果判据：代理只记录 `time_local` 秒级精度无法算并发间隔；HTTP/2 未开启或中间终止（代理终结后转发 HTTP/1.1 导致后端看不到流 ID，只能用代理侧连接字段）；0 条命中可能因窗口阈值过窄、时区/时钟漂移或字段采样丢失 ｜ 对应事件与日志字段：`request_id`/`trace_id`、`connection`/`connection_id`、`http2.stream_id`/`http_stream_id`、`request_time`、`request_start`/`msec`、`http.version`、账户伪匿名 ID、会话 ID 哈希、状态码与业务结果码；无固定 `<EVENT_ID>`（本地映射时写 `<EVENT_ID>`），日志路径 `<LOG_PATH>`、规则路径 `<RULE_PATH>` ｜ 来源与许可：PortSwigger Web Security Academy（Race conditions / HTTP/2 single-packet 研究公开原理说明）、RFC 9113（HTTP/2）、Nginx 官方文档，取得时间 2026-12-24；RFC 遵循 IETF Trust 版权条款，PortSwigger 材料按其网站许可，项目补写部分 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AUDIT-02`。业务幂等与状态机核对见 [业务逻辑与支付幂等.md](业务逻辑与支付幂等.md)，HTTP/2 协议与竞态机制资料见 [../竞态与幂等/README.md](../竞态与幂等/README.md)、[../HTTP协议/README.md](../HTTP协议/README.md)、[../业务逻辑/README.md](../业务逻辑/README.md)。

## 适用系统与版本

- 观测点优先级：**反向代理接入层日志** + **应用业务审计/交易日志** 双层关联。代理层能看到真实的连接并发、HTTP/2 流复用和微秒/毫秒级到达时间；应用层能看到业务状态最终是否被改变（例如优惠券真的核销了两次、余额真的多扣了一次）。只改客户端请求行看不出是否发生竞态，必须看并发到达与业务副作用。
- HTTP/2 多路复用基础（RFC 9113）：
  - 客户端发起的 HTTP/2 stream ID 为**奇数**且按流递增（`1, 3, 5, ...`）；客户端可在单条 TCP/TLS 连接上并发打开多个流，无需等待前一个响应返回。这是协议**合法设计**，所以「同一连接并发多个流」本身不是攻击判据。
  - 正常浏览器的并发流主要是静态资源（`GET` 图片/CSS/JS/字体）与少量 XHR/fetch；异常视角集中在同一账户对**同一状态变更接口**（`POST`/`PUT`/`PATCH`/`DELETE`，如兑换、提现、修改配额、领取奖励、投票、重置密码验证）的瞬时并发。
- 竞态触发形态：
  - **单包（single-packet）或尾包同步（last-byte sync）攻击**：客户端把多个请求缓冲到最后一部分字节（或最后 1 个包/TCP PSH）对齐发送，使多个请求几乎同一时刻到达应用。在代理日志上的表现是多个请求（跨不同 TCP 连接，或同一 HTTP/2 连接上的多个流）的 `request_start` 间隔极小（例如 ≤ 1–5 ms）且完成时间接近。
  - **HTTP/2 单连接流并发**：通过同一条 HTTP/2 连接一口气发出 N 个针对同一业务动作的并发流（流 ID 连续奇数递增，时间戳跨度极小），减少网络 RTT 抖动造成的自然错位。
  - **普通多连接脚本并发**：非单包同步但短时间高并发重放同一操作（比单包慢得多，常在几十到几百毫秒窗口内）。

## 权限与前提

- 只读分析边界：本卡 Python 分析器只读取落盘的 `<LOG_PATH>` JSONL 日志；主动并发验证（如用 Turbo Intruder 的 HTTP/2 single-packet 引擎或 `curl --parallel` 打自有靶场接口）必须只在隔离授权靶场执行，且测试账号余额、优惠券库存、接口幂等控制均由靶场脚本准备并负责回滚。
- 时钟与字段前提：
  - 代理与应用服务器时钟用同一 NTP 源同步；若跨系统做毫秒级窗口对齐，先抽查两边对同一 `request_id` 的记录时间差分布（正常网络+排队延迟稳定为正且方差小，若出现固定 ±500 ms 偏移说明时区配置不一致）。
  - Nginx 默认 `$time_local` 精度只有秒（如 `24/Dec/2026:10:00:01 +0000`），**无法**计算毫秒级并发间隔；必须启用 `$msec`（自 Unix epoch 起的毫秒级浮点秒数）或 `$time_iso8601` 配合高精度时钟字段，并记录 `$connection`（Nginx 连接序号）与 `$http2_stream_id`（HTTP/2 流 ID，非 HTTP/2 请求为空 `-`）。
- 隐私与脱敏：日志中的 `user_hash` 使用 HMAC 或加盐哈希伪匿名化后的账户标识（关联窗口内一致即可，不要明文写入手机号/身份证/邮箱）；`body_hash` 记录规范化请求体摘要（SHA-256）而不是完整报文，避免把密码/卡号写进分析日志。
- 占位符：`<LOG_PATH>`（合并或单独的 JSONL 日志路径）、`<RULE_PATH>`（Python 脚本或 Sigma/规则文件路径）、`<USER>`（账户标识占位）、`<TARGET_IP>`、`<EVENT_ID>`（SIEM 告警事件编号占位，Web 日志无原生 Windows 事件号）、`<ROUTE>`（关键业务路由模板，如 `/api/v1/coupons/redeem`）。

## 完整命令

### 1. Nginx 侧字段记录参考（配置片段，经变更审核后生效）

```nginx
# 记录毫秒级时间戳、连接号、HTTP/2 流 ID 与客户端请求头（不含完整敏感 body）
log_format race_json escape=json
  '{"ts_ms":"$msec","time":"$time_iso8601","conn":"$connection","h2_stream":"$http2_stream_id",'
  '"http_ver":"$server_protocol","src_ip":"$remote_addr","method":"$request_method",'
  '"uri":"$request_uri","status":$status,"req_time":$request_time,'
  '"req_id":"$http_x_request_id","trace_id":"$http_traceparent",'
  '"idem_key":"$http_idempotency_key","ua":"$http_user_agent"}';

access_log /var/log/nginx/race.json.log race_json;
```

参数就地说明：`$msec` 输出形如 `1735000000.123`（秒.毫秒），乘 1000 后即为毫秒时间戳；`$connection` 是当前连接在 worker 内的编号（Nginx 重用连接槽位时编号会复用，做跨长时间窗分析必须同时用 `client_ip` + `conn` 或按时间分段，不能假设 `$connection` 全局唯一）；`$http2_stream_id` 只在 HTTP/2 请求有值；`$http_x_request_id` 与 `$http_traceparent` 依赖客户端或上游网关传入并透传，若客户端可任意伪造 `X-Request-ID` 做关联，应用侧应以服务端生成的 trace/request ID 为准并覆盖日志关联键。

### 2. 离线 Python 并发与重复提交分析脚本

将脚本保存为 `race_audit.py`，运行：
`python race_audit.py <LOG_PATH> /api/v1/coupons/redeem 5`

第 3 个参数为要盯住的精确路由（或路径前缀正则），第 4 个参数为同账户在滑动窗口内的并发次数阈值（默认下面脚本按 2.0 秒窗口分组观察，阈值由第 4 参数控制）。

```python
import collections
import json
import re
import sys
from datetime import datetime

# 参数：<LOG_PATH>（JSONL），<ROUTE_PATTERN>（路由正则），<CONC_THRESHOLD>（窗口内请求数阈值）
LOG_PATH = sys.argv[1]
ROUTE_RE = re.compile(sys.argv[2])
THRESHOLD = int(sys.argv[3]) if len(sys.argv) > 3 else 5

WINDOW_MS = 2000          # 2 秒滑窗观察重复提交；同时单独计算 50 ms 超短窗（单包/尾包特征）
BURST_MS = 50
MUTATING_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}


def parse_ms(r):
    """优先使用毫秒级浮点秒字段 ts_ms（字符串），其次 ISO 时间戳 time；秒级 time_local 直接判精度不足。"""
    if r.get('ts_ms') is not None:
        try:
            return float(r['ts_ms']) * 1000.0
        except ValueError:
            return None
    t = r.get('time') or r.get('request_start')
    if not t or isinstance(t, str) and re.match(r'^\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2}$', t):
        return None
    try:
        s = str(t).strip().replace('Z', '+00:00')
        # 把任意位数的小数秒补齐/截断为 6 位微秒，兼容 Python 3.10 的 fromisoformat 限制
        s = re.sub(r'\.(\d+)', lambda m: '.' + (m.group(1) + '000000')[:6], s, count=1)
        return datetime.fromisoformat(s).timestamp() * 1000.0
    except ValueError:
        return None


rows = []
skipped_no_ms = 0
with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        method = str(r.get('method', '')).upper()
        route = str(r.get('route') or r.get('uri') or r.get('path') or '')
        route_path = route.split('?', 1)[0]
        if method not in MUTATING_METHODS or not ROUTE_RE.search(route_path):
            continue
        ms = parse_ms(r)
        if ms is None:
            skipped_no_ms += 1
            continue
        stream = str(r.get('h2_stream') or r.get('stream_id') or '-')
        rows.append({
            'ms': ms, 'user': str(r.get('user_hash') or r.get('user_id') or '<UNKNOWN_USER>'),
            'conn': str(r.get('conn') or r.get('connection_id') or '-'),
            'stream': stream, 'ip': r.get('src_ip') or r.get('remote_addr'),
            'route': route_path, 'status': r.get('status'),
            'biz': r.get('biz_result') or r.get('biz_code') or '',
            'idem': r.get('idem_key') or r.get('idempotency_key_hash') or '',
            'body': r.get('body_hash') or '', 'req_id': r.get('req_id') or r.get('request_id') or ''
        })

rows.sort(key=lambda x: x['ms'])
by_user_route = collections.defaultdict(list)
for x in rows:
    by_user_route[(x['user'], x['route'])].append(x)

alerts = 0
for (user, route), items in sorted(by_user_route.items()):
    n = len(items)
    # 1) 同账户同接口滑窗突发：对每条记录向后看 WINDOW_MS 内共有多少请求
    j = 0
    for i in range(n):
        while j < n and items[j]['ms'] - items[i]['ms'] <= WINDOW_MS:
            j += 1
        cnt = j - i
        # 超短突发窗内最小跨度与流信息
        burst = [x for x in items[i:j] if x['ms'] - items[i]['ms'] <= BURST_MS]
        conns = {x['conn'] for x in items[i:j]}
        streams = [x['stream'] for x in items[i:j] if x['stream'] != '-']
        idem_keys = {x['idem'] for x in items[i:j] if x['idem']}
        body_hashes = {x['body'] for x in items[i:j] if x['body']}
        if cnt >= THRESHOLD:
            print(json.dumps({
                'type': 'RACE_BURST', 'user': user, 'route': route, 'start_ms': items[i]['ms'],
                'count_in_2s': cnt, 'count_in_50ms': len(burst),
                'distinct_conns': len(conns), 'http2_streams': streams[:10],
                'statuses': [x['status'] for x in items[i:j]][:15],
                'distinct_idem_keys': len(idem_keys), 'distinct_body_hashes': len(body_hashes),
                'hint': '同一账户窗口内高频触发同一状态变更接口'
            }, ensure_ascii=False))
            alerts += 1
            # 跳过已报告的重叠窗口起点，避免每滑动 1 条重复刷屏
            break
    # 2) 同幂等键对应多个不同请求体摘要（键冲突或攻击者换 payload 重放同一键）
    by_idem = collections.defaultdict(set)
    for x in items:
        if x['idem'] and x['body']:
            by_idem[x['idem']].add(x['body'])
    for k, bh in by_idem.items():
        if len(bh) > 1:
            print(json.dumps({'type': 'IDEM_KEY_DIFF_BODY', 'user': user, 'route': route, 'idem_key': k, 'distinct_bodies': len(bh)}, ensure_ascii=False))
            alerts += 1

print(json.dumps({'summary': {'matched_requests': len(rows), 'skipped_missing_ms_precision': skipped_no_ms, 'alerts_emitted': alerts}}, ensure_ascii=False), file=sys.stderr)
```

参数就地说明：上面去重输出用 `break` 每个 `(user, route)` 只输出首个满足条件的突发（便于快速阅读清单，不追求一次列全所有窗口；工程化告警平台请用无重叠滚动窗口或去重抑制期）。`distinct_conns > 1` 且 `count_in_50ms >= 5` 指向多连接尾包同步/并发工具；`distinct_conns == 1` 且 `http2_streams` 有多个连续奇数 ID 指向单 HTTP/2 连接多流并发。脚本里 `biz` 字段读取了但样例判断在下一节「状态一致性核对」中展开——最终是否造成资损必须结合下面第 3 节或应用审计日志核对。

### 3. 关联应用审计日志核对「真实副作用」与 KQL 查询方向

离线关联思路（用 `req_id`/`trace_id` 把代理访问日志与应用审计日志 join 起来）：
1. 在应用审计日志里筛该 `(user, route)` 窗口内业务结果真正成功的条数（如 `biz_result == "SUCCESS"` 且对应核销记录 `state_after` 变更发生），如果窗口内有 **2 次以上成功副作用**而业务规则本应只允许 1 次（例如每个活动每人限领 1 次），这才是确认的竞态业务影响，而不只是「请求发得快」。
2. 若代理记录返回 `status=200` 有 8 条，但应用审计 `biz_result` 是 7 条 `DUPLICATE_REJECTED` + 1 条 `SUCCESS`（或数据库唯一约束 `duplicate key` 拦截），说明**幂等/锁防线生效**，攻击尝试存在但未造成资损——告警级别应区分「尝试（Attempt）」与「生效（Impact）」。

KQL 方向示例（字段按实际索引映射）：

```kusto
// 代理或应用日志表 GatewayAccessLogs；字段已映射为 ts_utc, user_hash, route, method, conn_id, h2_stream_id, status, biz_result
let TargetRoutes = dynamic(["/api/v1/coupons/redeem", "/api/v1/orders/withdraw"]);
GatewayAccessLogs
| where TimeGenerated > ago(1h)
| where method in ("POST","PUT","PATCH","DELETE") and route in (TargetRoutes)
| where isnotempty(user_hash)
| summarize
    ReqCount = count(),
    MinTs = min(ts_utc),
    MaxTs = max(ts_utc),
    DistinctConns = dcount(conn_id),
    Streams = make_set(h2_stream_id, 20),
    SuccessBiz = countif(biz_result == "SUCCESS"),
    Statuses = make_set(status, 10)
    by user_hash, route, bin(ts_utc, 2s)   // 2 秒固定桶做粗筛（跨桶边界的竞态会漏，配合滑动或交错桶降低边界漏报）
| where ReqCount >= 5
| extend SpanMs = datetime_diff('millisecond', MaxTs, MinTs)
| extend Tag = case(SpanMs <= 50 and DistinctConns >= 3, "MultiConnMicroBurst",
                    SpanMs <= 50 and DistinctConns == 1 and array_length(Streams) >= 3, "SingleConnH2StreamBurst",
                    "GeneralConcurrentBurst")
| order by SpanMs asc
```

参数就地说明：`bin(ts_utc, 2s)` 是固定时间桶切分，若竞态请求恰好横跨两个相邻桶边界（例如第 1999 ms 和第 2001 ms）会被分到两个桶里各只有一半计数导致漏报。补救方法：固定桶只用于粗筛告警起点，命中后再用 `GatewayAccessLogs` 对 `user_hash` 在该时间点前后 2 秒做精确二次滑窗确认（Python 脚本里的双指针窗口没有跨桶边界问题，因此优先用 Python 脚本做离线精算）。

## 预期输出或字段样例

单条代理 JSONL 记录合成样例：
```json
{"ts_ms":"1735000000.123","time":"2026-12-23T21:46:40.123+00:00","conn":"18452","h2_stream":"9","http_ver":"HTTP/2.0","src_ip":"192.0.2.88","method":"POST","uri":"/api/v1/coupons/redeem","status":200,"req_time":0.031,"req_id":"req-7f3a21","idem_key":"","ua":"custom-client/1.0"}
```

单连接 HTTP/2 多流突发的脚本输出样例（合成）：
```json
{"type": "RACE_BURST", "user": "uhash_9a12", "route": "/api/v1/coupons/redeem", "start_ms": 1735000000123.0, "count_in_2s": 12, "count_in_50ms": 12, "distinct_conns": 1, "http2_streams": ["9", "11", "13", "15", "17", "19", "21", "23", "25", "27"], "statuses": [200, 200, 200, 409, 409, 200, 409, 200, 200, 409, 409, 200], "distinct_idem_keys": 0, "distinct_body_hashes": 1, "hint": "同一账户窗口内高频触发同一状态变更接口"}
```
字段判读：单连接 `distinct_conns=1`、连续奇数 `http2_streams`、`50ms` 内 12 个请求、`distinct_body_hashes=1`（完全相同的请求体反复提交），且未携带幂等键 `idem_key=""`，如果配合应用审计 `biz_result` 出现多条 `SUCCESS`（业务只允许 1 次成功），即构成高置信竞态/重放异常证据。若 `statuses` 有多个 200 但应用 `biz_result` 只有 1 个成功（幂等查询接口语义返回相同结果不算重复副作用），要以业务状态变更记录而非 HTTP 200 计数为准。

## 失败或空结果判据

- `skipped_missing_ms_precision` 数值很大且结果全空：日志只配了秒级 `time_local`（如 `24/Dec/2026:10:00:01 +0000`），脚本主动判为精度不足跳过——核对 `log_format` 是否包含 `$msec`，或在应用网关侧补毫秒/微秒时间戳字段。
- `conn` 全为 `-` 或 `h2_stream` 全为 `-`：请求不是 HTTP/2（例如客户端到 CDN 是 H2，但 CDN 到源站回源用的是 HTTP/1.1，源站 Nginx 自然记不到 HTTP/2 流 ID！）——这时**必须从边缘 CDN/网关的日志取 HTTP/2 流字段**，源站只能用客户端源 IP（CDN 出口 IP 需先按可信 XFF 还原真实客户端 IP）和到达时间做并发分析。同时检查代理 `location` 是否把 keepalive 关掉了（`keepalive_timeout 0;` 或 `Connection: close` 会让 HTTP/2 单连接多流消失变成多 TCP 连接，影响 H2 特征观测但不影响时间窗并发观测）。
- Python 脚本报 `invalid syntax` 或编码异常：确认使用 Python 3.8+（本卡用 3.10+ 语法习惯），文件以 UTF-8 保存；Windows PowerShell 里若用 `>` 把输出重定向写文件，注意 PowerShell 5.1 默认 UTF-16 编码，分析管道读取时用 `| Out-File -Encoding utf8`。
- KQL `datetime_diff('millisecond', MaxTs, MinTs)` 报错或结果顺序不对：KQL `datetime_diff` 参数顺序是 `datetime_diff('period', datetime1, datetime2)` = `datetime1 - datetime2`，脚本中 `MaxTs` 在前 `MinTs` 在后得出正跨度，若交换会得负值导致 `SpanMs <= 50` 把相隔 1.9 秒的请求也误标为微突发——务必核对参数顺序。
- 窗口内 `user_hash` 全变成 `<UNKNOWN_USER>` 或大量相同：未登录接口（如登录前密码重置第一步、公开领券页）没有会话账户字段时脚本退回到 `<UNKNOWN_USER>`，所有未登录请求被合并成同一个「用户」造成全站超大误报！未登录场景下分组键应换成 `client_ip + device_fingerprint_hash`（或手机号哈希等目标标识）并加白已知 NAT 出口（如企业网关/运营商 CGNAT），不要直接用全局 `<UNKNOWN_USER>` 分组。
- 0 告警不等于不存在竞态：低频率「慢竞态」（两次请求相隔 3–10 秒，利用后端定时任务/批处理窗口或异步队列延迟做 TOCTOU）不在 2 秒窗口内。慢竞态要靠**状态机与不变量核对**（如 `balance_after = balance_before - amount` 是否违反非负约束、对账表 `ledger` 借贷是否平衡、最终库存是否出现负数）发现，这链接 [业务逻辑与支付幂等.md](业务逻辑与支付幂等.md) 一起执行。

## 对应事件与日志字段

- **反向代理访问日志字段**（字段名按采集格式映射）：
  - 时间与连接：`msec` / `ts_ms`（Unix epoch 秒小数，建议精度到毫秒或微秒）、`request_start` / `http.request.start_time`、`request_time`（处理耗时秒）、`connection` / `conn` / `connection.id`、`http2.stream_id` / `h2_stream` / `http.stream_id`（HTTP/2 流 ID，奇数）、`http.version`（`HTTP/2.0` 或 `2`/`2.0`）、`ssl_protocol` / TLS 会话复用标识（辅助判断同客户端连接）。
  - 请求身份与载荷摘要：`request_method`、`uri` / `request_uri`（原始路径）与规范化 `route`（框架路由模板，如 `/api/orders/<order_id>/pay`，用模板而非含具体订单号的原始 URI 做分组，否则每个不同订单号单独分组导致同账户跨订单并发分散计数）、`src_ip` / `client_ip`（穿透可信代理还原后的客户端 IP）、`user_agent`、`http_version`。
  - 幂等与重放观测：`idempotency_key` 或其 HMAC/哈希（`idem_key` / `http.idempotency_key`）、请求体规范化哈希 `body_hash`、头 `X-Request-ID` / `traceparent`（`trace_id`）。
  - 响应字段：`status`（状态码，注意 HTTP 200 但业务体返回 `{"code":10001,"msg":"已领取"}` 的情况，所以必须结合业务响应码 `biz_code` 或应用审计）、`response_bytes`（响应字节数——完全相同的错误响应往往字节数完全一致，而新生成的订单/凭证响应含随机 ID 导致长度变化；仅作启发式线索，不作唯一判据）。
- **应用审计/交易日志字段**：`trace_id` / `request_id`（与代理关联键）、`account_id_hash` / `user_id`、`biz_action`（业务动作枚举，如 `coupon_redeem`、`withdraw`、`password_reset_verify`）、`biz_result`（业务结果码，如 `SUCCESS`、`DUPLICATE`、`INSUFFICIENT_STOCK`）、`from_status`/`to_status`（状态迁移前后值）、`biz_entity_id`（订单号/券实例 ID，用哈希）、`db_tx_id` / 事务提交时间、`unique_violation_count` 或数据库唯一约束冲突码（如 PostgreSQL SQLSTATE `23505`，表示被唯一索引拦截）。
- **SIEM/Windows `<EVENT_ID>`**：本观测主要基于 Web/应用/代理结构化日志，无固定原生 Windows `<EVENT_ID>`；若 SIEM 将自定义告警落地为事件，用 `<EVENT_ID>` 占位并写清告警自定义字段 `alert_type=RACE_BURST`、`<LOG_PATH>` 为原始日志导出位置。

## 误报与调优

- **前端正常双击 / 网络重试 / 浏览器重发**：移动网络弱网重试、页面双击按钮可能在几百毫秒内发 2–3 个相同请求。单账户 2 秒内只有 2–3 个请求且都有相同幂等键并被后端去重，不应直接报高危竞态攻击。默认阈值建议从「≥ 5 且 50 ms 内 ≥ 4」起步灰度，按接口业务风险调整（提现接口可以把阈值降到 ≥ 3 更敏感，普通点赞接口阈值调高或直接豁免）。
- **合法批量接口与自动化客户端**：官方移动 App 的离线同步、客户端启动时并发拉取配置/批量提交埋点、企业 ERP 自动对账脚本会对多个不同实体并发请求。通过「`distinct_bodies > 1`（不同订单各自提交）+ 不同业务实体 ID + 已知官方 UA/SDK 指纹 + 固定机器 IP 白名单」降权；对**同一 `body_hash` 或同一业务实体 ID** 的高频并发提高权重（正常业务很少在同一毫秒内对同一订单做 10 次完全相同的付款提交）。
- **CGNAT 与共享办公出口**：把 `src_ip` 当唯一分组键会在运营商 CGNAT 或大型企业 NAT 后合并数千用户。分组优先级为：`user_id_hash`（登录态）> `device_id_hash + route`（设备）> 未登录业务的 `target_subject_hash + route`（如对目标手机号哈希，而非 IP）；IP 只作辅助聚合维度。
- **跨桶边界漏报与阈值调优**：固定时间桶（KQL `bin()`）只作粗筛，命中后二次滑窗；告警抑制（同一 `user_hash + route` 5 分钟内合并为一条告警并累计次数）避免脚本持续发送导致告警风暴。每次调整阈值后，用之前收集的已确认攻击样本与正常高峰流量回放跑一遍 Python 脚本，记录精确率与召回变化（回归证据存 `work/` 或检测平台测试记录，证据状态如实标 `文档核对` 或 `靶场实测`）。

## 来源与许可

来源：项目补写，参考 RFC 9113《HTTP/2》（https://www.rfc-editor.org/rfc/rfc9113.html ，客户端发起流 ID 为奇数等协议事实）、PortSwigger Web Security Academy 竞态条件与 single-packet attack 公开原理文章（https://portswigger.net/web-security/race-conditions ，仅引用检测原理概念）、Nginx `ngx_http_log_module` 变量文档（https://nginx.org/en/docs/http/ngx_http_log_module.html ，`$msec`/`$connection`/`$http2_stream_id` 说明）与 [../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md)。版本：RFC 9113（2022 年 6 月发布，HTTP/2 当前标准）、Nginx 1.25+、Python 3.10+；取得时间 2026-12-24；许可：RFC 内容遵循 IETF Trust Legal Provisions 版权条款，PortSwigger 网站内容遵循其原版权许可（本卡未复制原文段落，仅参考机制概念补写），项目补写脚本与正文 MIT；适用条件：仅在隔离授权环境做主动并发测试，线上以只读日志分析与基线核对为主，测试脚本与合成样例不含真实用户 PII 或凭据。

## 证据状态

证据状态：文档核对。Python 分析逻辑与查询按语法静态核对，未在靶场执行单包/HTTP/2 竞态攻击验证命中，所有示例时间戳、流 ID 与输出均为合成值。
