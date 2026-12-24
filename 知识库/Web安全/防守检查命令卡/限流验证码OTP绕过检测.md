# 限流、验证码与 OTP 绕过检测

适用系统与版本：Web/API 登录、密码重置、短信/邮箱验证码、TOTP 多因素认证与接口限流网关（Nginx limit_req、Envoy rate limit、API 网关限流插件、应用层 Redis 令牌桶/计数器）与验证码服务（Cloudflare Turnstile、Google reCAPTCHA v2/v3、极验或自建验证码）日志；离线 Python 3.10+ 与 KQL/Sigma 规则 ｜ 权限与前提：可只读访问网关访问日志、限流/验证码服务返回日志与应用认证审计日志；已明确网关与后端之间可信代理链（决定能否信任 `X-Forwarded-For`）；**严禁在任何日志中记录明文密码、明文短信验证码、完整 TOTP 码或明文会话 Cookie** ｜ 完整命令：见下文「完整命令」（离线 Python 多维度窗口分析脚本、KQL 查询、Sigma 关联规则模板）｜ 预期输出或字段样例：HTTP `429` 与 `Retry-After`、`rate_limit_hit`、`captcha_verify_result`/`captcha_error_codes`（如 `timeout-or-duplicate`）、`otp_verify_result`/`otp_attempt_no`、`challenge_id_hash`、`claimed_xff_list` 数量异常（见下文）｜ 失败或空结果判据：429 未记录单独事件只靠状态码统计；限流器为单机内存计数导致多实例下每个节点计数偏低；代理透传客户端伪造 XFF 使按 IP 限流失效；0 告警可能是阈值高于攻击分布或日志采样丢弃（见下文）｜ 对应事件与日志字段：`status`/`http_status`、`rate_limit_key`、`rate_limit_remaining`、`limiter_window_start`、`retry_after`、`captcha_provider`、`captcha_verify_result`、`captcha_error_codes`、`captcha_hostname`、`otp_channel`、`otp_verify_result`、`otp_attempt_count`、`otp_max_attempts`、`challenge_id_hash`、`account_hash`、`session_id_hash`、`device_hash`、`peer_ip`、`client_ip`（可信链解析后）、`xff_header_raw`；无固定 Windows `<EVENT_ID>`，日志路径 `<LOG_PATH>`、规则路径 `<RULE_PATH>` ｜ 来源与许可：OWASP Cheat Sheet（Authentication、Multifactor Authentication、Credential Stuffing 防护与 WSTG 认证测试思路）、Cloudflare Turnstile 服务端校验响应文档、RFC 6238（TOTP），取得时间 2026-12-24；OWASP CC BY-SA 4.0、IETF 文档按其版权条款、Cloudflare 文档按其站点许可，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AUDIT-05`。验证码与限流专题机制见 [../限流与验证码/README.md](../限流与验证码/README.md)、[../限流与资源配额/README.md](../限流与资源配额/README.md)，MFA 机制见 [../多因素认证/README.md](../多因素认证/README.md)，串联账户接管时间线见 [登录重置与ATO检测链.md](登录重置与ATO检测链.md)。

## 适用系统与版本

- 覆盖四个相互衔接的观测面：
  1. **限流层**：网关/应用限流规则是否触发（HTTP `429 Too Many Requests`、响应头 `Retry-After`、限流器内部 `limiter_hit`/`throttled` 事件）、限流键维度（按 IP、按账户、按 API Key、按设备）与实际攻击分布是否错配。
  2. **验证码层**：验证码校验接口调用日志与客户端业务提交是否一致——例如业务接口在验证码 token 为空、校验返回 `false` 或根本没有调用验证码校验时，仍然返回业务成功。
  3. **OTP 层**：一次性密码（短信/语音 OTP、TOTP、邮箱动态码）的尝试次数、挑战 ID（`challenge_id`）、有效期（TTL，如短信码常见 5 分钟，具体以业务设定为准）与最大尝试次数（如单码允许试错 5 次后作废）。
  4. **绕过技术对应的观测异常**：
     - **分布式低速爆破/密码喷洒（绕过单 IP 速率阈值）**：攻击者用代理池/住宅代理让每次请求来自不同 IP，使单 IP 计数永不超限，但同一目标账户失败次数线性上升，或同一小批 IP 尝试极多不同账户。
     - **伪造 X-Forwarded-For 绕过 IP 限流**：若边缘代理没有覆盖/清洗客户端传入的 `X-Forwarded-For`（XFF）头，而后端直接取 XFF 第一个值当客户端 IP，攻击者每次随机写 XFF 就能让限流键变成随机字符串；此时日志里「后端用于限流的 IP」不断变，但「真实 TCP 对端 IP」或「会话/设备」不变，且外部 IP 与 TCP 对端分布极度不一致。
     - **挑战重置绕过 OTP 试错上限**：单条 OTP 最多试 5 次后作废，但如果「重新发送验证码」接口没限流或不需要二次验证，攻击者每试 4 次就调一次「重新生成 challenge」拿新 `challenge_id`，导致**单个 challenge 内失败次数始终 ≤ 4**，而同一账户总失败数与 challenge 创建数暴涨。只看单 challenge 的 `otp_attempt_count` 完全抓不到！
     - **TOTP 时间窗重放**：标准 TOTP（RFC 6238）30 秒时间步内同一个有效码可被用两次（如果服务端没记「该时间步已使用」标记）。观测「同一账户在相同或相邻 TOTP 时间步内用同一验证码哈希/时间步值成功认证 ≥ 2 次（跨不同会话/设备）」——注意 TOTP 是确定性算法，正常用户在手机时间差 30 秒附近也可能在相邻窗口连续输入同一个码（但服务端通常只接受当前 ±1 步），所以仅在 `session_id_hash` 不同或来源 IP 差异大时提升权重。
- 字段脱敏原则：审计日志记录 `otp_verify_result`（`SUCCESS`/`MISMATCH`/`EXPIRED`/`TOO_MANY_ATTEMPTS`/`CHALLENGE_NOT_FOUND`）即可，**不要记录用户输入的 OTP 值**；`challenge_id` 本身不直接等价于口令，但为防会话追踪滥用建议记其哈希（`challenge_id_hash`）。

## 权限与前提

- 只读边界：本卡脚本只分析导出的 JSONL 日志 `<LOG_PATH>`，不请求验证码接口、不发送 OTP 短信、不对任何接口做压测。验证规则命中时在隔离授权环境用测试账户构造合成失败事件或直接喂合成 JSONL 给分析脚本（推荐后者，零外部副作用）。
- 可信代理链前提：先向网络/运维确认最外层入口代理是否**覆盖**（而非追加拼接）客户端传来的 `X-Forwarded-For`、`X-Real-IP` 头。下面脚本同时读两个字段：
  - `peer_ip`：直接 TCP 对端 IP（若后端直连公网则是真实客户端 IP；若前面有 LB/Nginx 反代且后端取 `remote_addr`，则 `peer_ip` 是最后一跳代理 IP）。
  - `client_ip`：后端或网关解析后实际用来限流/记录的「客户端 IP」。
  - 若两者经常不一致且 `xff_header_raw` 存在多个随机值，重点看 `client_ip` 是否可被伪造。
- 占位符：`<LOG_PATH>`（JSONL 日志路径）、`<RULE_PATH>`（规则 YAML 路径）、`<USER>`（账户标识，脚本中统一哈希/伪匿名 `account_hash`）、`<TARGET_IP>`、`<EVENT_ID>`（SIEM 事件编号占位）、`<DOMAIN>`（验证码 `hostname` 基线域名，如 `example.com`）。

## 完整命令

### 1. 离线 Python 多维窗口分析脚本（识别上述四类绕过）

保存为 `ratelimit_otp_audit.py`，运行：
`python ratelimit_otp_audit.py <LOG_PATH>`

输入 JSONL 每行一条认证/验证码/OTP/限流审计记录，字段示例见下一节。脚本只读文件并打印检测结果 JSON。

```python
import collections
import json
import sys
from datetime import datetime

LOG_PATH = sys.argv[1]
WIN_SEC = 300           # 5 分钟观察窗
BRUTE_PER_USER_OTP = 15 # 单账户窗口内 OTP 失败阈值（按业务正常误输分布调整）
IP_ACCOUNT_FANOUT = 30  # 单 IP/键窗口内尝试的不同账户数阈值（密码喷洒指标）
CHALLENGE_RATE = 8      # 单账户 5 分钟内申请 OTP challenge 次数阈值（挑战重置指标）


def ts(r):
    s = r.get('time') or r.get('ts') or r.get('recv_time')
    if not s:
        return None
    s = str(s).replace('Z', '+00:00')
    try:
        return datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


evs = []
parse_fail = 0
with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            parse_fail += 1
            continue
        t = ts(r)
        if t is None:
            parse_fail += 1
            continue
        r['_t'] = t
        evs.append(r)

evs.sort(key=lambda x: x['_t'])
alerts = 0


def emit(kind, data):
    global alerts
    alerts += 1
    print(json.dumps({'alert': kind, **data}, ensure_ascii=False))


# A) 单账户 OTP 失败跨 challenge 扩散 & 挑战重置频率
otp_fails = [r for r in evs if r.get('otp_verify_result') in ('MISMATCH', 'EXPIRED', 'TOO_MANY_ATTEMPTS')]
by_acct_fails = collections.defaultdict(list)
for r in otp_fails:
    by_acct_fails[r.get('account_hash') or r.get('account_id') or '<NO_ACCT>'].append(r)

for acct, lst in by_acct_fails.items():
    # 按账户找 5 分钟滑窗（锚定每段首个事件向后看 300s，避免 O(N^2) 爆炸）
    i = 0
    while i < len(lst):
        j = i
        while j < len(lst) and lst[j]['_t'] - lst[i]['_t'] <= WIN_SEC:
            j += 1
        seg = lst[i:j]
        if len(seg) >= BRUTE_PER_USER_OTP:
            challenges = {x.get('challenge_id_hash') for x in seg if x.get('challenge_id_hash')}
            ips = {x.get('client_ip') for x in seg if x.get('client_ip')}
            emit('OTP_BRUTE_FORCE_SPREAD', {
                'account': acct, 'window_start': lst[i].get('time'), 'fail_count_5m': len(seg),
                'distinct_challenges': len(challenges), 'distinct_client_ips': len(ips),
                'note': 'distinct_challenges 高说明伴随频繁重新申请挑战（挑战重置绕过）；单 challenge 内失败数可能未超上限'
            })
            i = j   # 非重叠推进
        else:
            i += 1

# B) 频繁创建 OTP challenge（重新发送/生成挑战被滥用）
created = [r for r in evs if r.get('event') in ('otp_challenge_created', 'sms_otp_sent', 'otp_resend')]
by_acct_c = collections.defaultdict(list)
for r in created:
    by_acct_c[r.get('account_hash') or r.get('account_id') or '<NO_ACCT>'].append(r)
for acct, lst in by_acct_c.items():
    for i in range(len(lst)):
        cnt = sum(1 for x in lst[i:] if x['_t'] - lst[i]['_t'] <= WIN_SEC)
        if cnt >= CHALLENGE_RATE:
            emit('OTP_CHALLENGE_RESEND_BURST', {'account': acct, 'time': lst[i].get('time'), 'create_count_5m': cnt})
            break

# C) 验证码未通过但业务请求仍成功（绕过校验/服务端未强制校验）
for r in evs:
    if r.get('route_protected_by_captcha') is True or r.get('captcha_expected') is True:
        cres = str(r.get('captcha_verify_result') or '').upper()
        biz_ok = (r.get('biz_result') in ('SUCCESS', 'OK', 'LOGGED_IN')) or (r.get('status') == 200 and r.get('biz_success') is True)
        if biz_ok and (cres in ('', 'MISSING', 'SKIPPED', 'FALSE', 'FAILED', 'INVALID') or r.get('captcha_token_present') is False):
            emit('CAPTCHA_NOT_VERIFIED_BUT_SUCCESS', {
                'time': r.get('time'), 'account': r.get('account_hash'), 'client_ip': r.get('client_ip'),
                'route': r.get('route'), 'captcha_result': cres or 'EMPTY', 'status': r.get('status'),
                'detail': '重点核对是否为客户端可控参数跳过（如 captchaRequired=false）或服务端只在前端校验验证码'
            })

# D) 限流键可伪造观测：后端限流键（client_ip）与 TCP 对端/转发头差异大，或大量不同 client_ip 共享同一 TCP peer_ip 或 device_hash
peer_groups = collections.defaultdict(set)
xff_spread = collections.defaultdict(list)
for r in evs:
    if r.get('captcha_verify_result') in ('FAILED', 'INVALID') or r.get('otp_verify_result') == 'MISMATCH' or r.get('event') == 'login_failed':
        peer = r.get('peer_ip')
        cip = r.get('client_ip')
        dev = r.get('device_hash') or r.get('session_id_hash')
        if peer and cip and peer != cip:
            peer_groups[peer].add(cip)
        if cip and dev:
            xff_spread[dev].append(cip)

for peer, cips in peer_groups.items():
    if len(cips) >= IP_ACCOUNT_FANOUT:
        emit('RATE_LIMIT_IP_KEY_SPOOFING_SUSPECT', {
            'peer_ip': peer, 'distinct_backend_client_ips': len(cips),
            'note': '同一 TCP 对端 IP 对应大量不同后端记录客户端 IP：若后端信任未清洗的 X-Forwarded-For，攻击者可随机改 XFF 绕过按 IP 限流'
        })

# E) 密码喷洒/分布式低速爆破：单 client_ip 窗口内尝试大量不同账户
ip_accts = collections.defaultdict(set)
ip_cnt = collections.Counter()
for r in evs:
    if r.get('event') in ('login_failed', 'auth_failed') or r.get('otp_verify_result') == 'MISMATCH':
        ip = r.get('client_ip')
        acct = r.get('account_hash') or r.get('account_id')
        if ip and acct:
            ip_accts[ip].add(acct)
            ip_cnt[ip] += 1
for ip, accts in ip_accts.items():
    if len(accts) >= IP_ACCOUNT_FANOUT:
        emit('PASSWORD_SPRAYING_PER_IP', {'client_ip': ip, 'distinct_accounts': len(accts), 'total_fails': ip_cnt[ip]})

print(json.dumps({'summary': {'events_parsed': len(evs), 'parse_or_time_skipped': parse_fail, 'alerts': alerts}}, ensure_ascii=False), file=sys.stderr)
```

参数就地说明：脚本里 `timestamp` 解析用了 `datetime.fromisoformat`（Python 3.10 支持 `+00:00` 与 3 或 6 位小数秒；若你的应用写纳秒 9 位小数时间戳，可参照 [业务逻辑与支付幂等.md](业务逻辑与支付幂等.md) 中给 `parse_iso` 加正则截断小数位的方式处理）。`peer_ip` 在反向代理后若取 Nginx `remote_addr` 得到的会是同网段几台反代 IP，导致规则 D「同一 peer_ip 对应大量不同 client_ip」把正常网关转发全部误报——所以规则 D 只有在 `peer_ip` 是**真实公网客户端直连 IP**（或加了可信 CDN 网段外判定）时才适用；在有 LB 的环境中把规则 D 的分组键换成 `tls_ja4` / `tls_ja3` 指纹 + `user_agent` 或固定设备指纹与 `client_ip` 的关系来辅助判断。

### 2. KQL 查询（SIEM 在线统计限流与 OTP 异常分布）

```kusto
// AuthEvents 为统一认证/限流审计表（字段按实际列名替换）
let Window = 5m;
let IpAllowlist = dynamic(["192.0.2.10"]); // 监控探针或授权漏扫源 IP，按实际替换并最小化
let UserThreshold = 15;
let SprayIpThreshold = 30;
let Base = AuthEvents
    | where TimeGenerated > ago(24h) and todatetime(TimeGenerated) >= ago(24h)
    | extend T = TimeGenerated;
union
// 1) 429 状态与 Retry-After 汇总：看 429 是否集中在少数正常用户身上（误伤）或突然骤降伴随单账户失败暴涨
(Base | where toint(status) == 429
 | summarize Count429 = count(), UniqueAccounts = dcount(account_hash) by bin(T, 5m)
 | extend Metric = "RateLimit429Trend"),
// 2) 单账户 OTP 失败与验证码失败滑动粗筛（固定桶初筛，命中后需回看前后精确窗口）
(Base | where otp_verify_result in ("MISMATCH","EXPIRED") or captcha_verify_result in ("FAILED","INVALID")
 | summarize FailCount = count(), DistinctChallenges = dcount(challenge_id_hash), DistinctIPs = dcount(client_ip)
     by account_hash, bin(T, Window)
 | where FailCount >= UserThreshold
 | extend Metric = "UserOtpCaptchaFailureBurst"),
// 3) 单 IP 密码喷洒（单 IP 试多账户）
(Base | where event in ("login_failed","auth_failed") and client_ip !in~ (IpAllowlist)
 | summarize FailCount = count(), DistinctAccounts = dcount(account_hash) by client_ip, bin(T, 10m)
 | where DistinctAccounts >= SprayIpThreshold
 | extend Metric = "PasswordSprayPerIp"),
// 4) 非 429 高失败率趋势：全站 OTP/登录失败很多但 429 触发量很少时，用于人工对照限流阈值是否过高或未覆盖该接口
(Base | summarize Fails = countif(otp_verify_result == "MISMATCH" or event == "login_failed"),
                      Hits429 = countif(toint(status) == 429) by bin(T, 5m)
 | extend Metric = "FailureVs429Trend")
| order by T desc
```

注：合并多类不同列的 union 时，KQL 会自动把各分支没有的列补成 null——方便一张结果表看趋势，但生产告警建议拆成独立查询分别接告警规则与阈值，不要把宽表 union 直接塞一个告警条件；第 4 分支 `Fails` 与 `Hits429` 是同一时间桶的总量计数对照，不是按账户关联的计数，具体定位到账户需用第 2 分支或 Python 脚本看明细。

### 3. Sigma 关联规则方向（多窗口计数）

Sigma v2.1.0 的 correlation 规范支持事件计数窗口聚合（规范说明见库内 [../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md) 与 Sigma correlation 规范）。示例：

```yaml
title: Excessive OTP Verification Failures Per Account Within Five Minutes
id: 9a4e2c71-6b13-4f89-b028-7e1d5a3c9f22
status: experimental
logsource:
  category: application
  product: custom_auth   # 按自家认证审计日志源映射 logsource，写清定义文件或采集标签
detection:
  selection:
    otp_verify_result:
      - MISMATCH
      - EXPIRED
      - TOO_MANY_ATTEMPTS
  condition: selection
correlation:
  type: event_count
  timespan: 5m
  group-by:
    - account_hash   # 后端字段名按映射改（如 winlog 不适用，这里走通用 JSON 字段）
  condition:
    gte: 15
level: medium
falsepositives:
  - 用户本人忘记短信码连续输错并点重新发送（单人自误通常挑战数少且总失败 < 15，阈值按客服工单误输分布调整）
  - 企业自助密码找回页面会话超时后用户反复提交旧验证码
---
title: Captcha Protected Endpoint Succeeds Without Valid Captcha Verification
id: 4b7d1f83-2e95-4a06-c713-8f2b6e9d0a44
status: experimental
logsource:
  category: application
  product: custom_auth
detection:
  protected:
    captcha_expected:
      - true
  bad_captcha:
    captcha_verify_result:
      - FAILED
      - INVALID
      - SKIPPED
      - MISSING
  success:
    biz_result:
      - SUCCESS
      - OK
  condition: protected and bad_captcha and success
level: high
falsepositives:
  - 验证码服务临时故障时业务配置了明确审批过的降级放行（fail-open）策略——若存在该设计，必须将降级事件单独打 `captcha_fail_open_approved=true` 标签区分，不能把正常跳过和攻击跳过混在一起
```

注意：Sigma correlation 规则转成后端查询（如 Splunk/Elasticsearch/Sentinel）需要后端插件支持 `correlation`（部分 pySigma 后端插件尚未实现 correlation 转换）。转换前用 `sigma convert -t <TARGET> <RULE_PATH>` 看能否生成聚合查询；若插件报不支持 correlation，就按转换提示拆成普通规则 + 目标 SIEM 原生告警窗口配置（或用上面第 2 节 KQL 代替）。第二条非关联规则是独立 YAML 文档，可单独转换，但 `captcha_verify_result` 若在你的日志里只有空字符串 `""` 或布尔值 `false`（如 `captcha_ok: false`），把字段值改成实际记录形式，避免枚举值对不上导致 0 命中。

## 预期输出或字段样例

正常单条限流/OTP 审计 JSONL 合成样例（文档网段 IP）：
```json
{"time":"2026-12-24T05:12:01.100Z","event":"otp_verify_failed","route":"/api/auth/otp/verify","account_hash":"u_7a91","peer_ip":"192.0.2.50","client_ip":"192.0.2.50","otp_channel":"sms","otp_verify_result":"MISMATCH","otp_attempt_count":2,"otp_max_attempts":5,"challenge_id_hash":"ch_8841","status":401}
```
限流命中合成样例：
```json
{"time":"2026-12-24T05:12:05.000Z","event":"rate_limit_exceeded","limiter_name":"login_otp_per_ip","rate_limit_key_hash":"lk_99f2","limiter_window_sec":60,"limit_remaining":0,"retry_after":58,"status":429,"client_ip":"192.0.2.50"}
```
关键字段与判据对应：
- `limiter_window_sec` / `limiter_window_start` / `limit_remaining`：令牌桶或固定窗剩余令牌。判断「限流器是否真的在工作」看：压力上来时 `limit_remaining` 是否按速率递减到 0 并触发 `429`；如果 `limit_remaining` 一直是正数或恒定不变，说明限流计数键根本没命中同一桶（例如键里混入了每次变化的 header 或时间戳）。
- 429 响应头 `Retry-After`：RFC 9110 定义可为秒数（如 `58`）或 HTTP-date——**不要把它当 HTTP 状态码**，日志字段是响应头 `retry_after`。正常客户端收到 429 后应等到 `Retry-After` 再重试；观测到同一来源忽略 429 仍高速猛发（收到 429 后请求间隔依然 < 100 ms 持续数分钟），说明对方是恶意自动化脚本而非普通用户（普通用户手动点按钮做不到），可作为升权上下文。
- `captcha_error_codes`：Cloudflare Turnstile 与 reCAPTCHA 常见错误码包括 `timeout-or-duplicate`（token 过期或已被用过——正常重试旧 token 也会触发，但**单个 token 被几十上百次不同请求反复提交**就是典型重放/脚本抓包复用 token 的指标）、`invalid-input-response`（伪造或畸形 token）、`invalid-input-secret`（服务端密钥配置错误，造成全员验证码全失败——这种情况伴随**全体用户**成功率掉到 0%，是运维配置事故而非针对个人的爆破，要先排除）。

## 失败或空结果判据

- 输出恒为空但 `events_parsed` 为 0、`parse_or_time_skipped` 很大：
  - JSON 解析失败：`json.loads` 失败计数在 `parse_fail` 中。常见原因是日志被 SIEM 导出成「带外层 `message` 字符串字段的嵌套 JSON」（真正的字段在 `json.loads(r['message'])` 里），或文件是 CSV 不是 JSONL。
  - 时间解析失败：`time` 字段用了 `24/Dec/2026:05:12:01 +0000` 格式，`fromisoformat` 解析失败被跳过——把 `time` 字段名和格式按实际数据补一个 `strptime` 分支（如 `datetime.strptime(s[:20], '%d/%b/%Y:%H:%M:%S')`），并统一时区。
- 脚本 `events_parsed` 正常但规则 C（验证码绕过）0 条：检查日志里验证码字段的实际取值。如果后端记录的是 `captcha_ok: true/false` 而没有 `captcha_verify_result`，脚本读 `cres` 恒为 `''`——但脚本条件里包含 `cres in ('', ...)` 理论上空串也会命中，前提是你把字段映射填上了 `captcha_expected: true`（很多系统日志**不记** `captcha_expected`，那规则 C 的 `r.get('captcha_expected') is True` 条件永远为假而静默跳过！）。核对失败方法：先跑一行快速字段检查 `python -c "import json,collections;print(collections.Counter(json.loads(l).get('route') for l in open('<LOG_PATH>') if l.strip()).most_common(10))"`（PowerShell 下引号嵌套改用脚本文件执行），确认目标路由名与标志字段是否存在。
- 全局限流规则一直 0 命中但确认有爆破：
  - 多实例部署计数割裂：应用层用本地内存计数（如 Guava RateLimiter、Caffeine）而不是 Redis 集中计数，8 个 Pod 各扛一部分请求，单 Pod 看到的速率只有 1/8，单 Pod 阈值永不触发，但应用审计日志汇总后单账户总失败极高——所以本卡基于**应用审计日志**而不是只看应用本地限流器事件，能补这一盲区。
  - 日志采样（sampling）丢包：部分网关对高频请求采样记录（如 10 取 1），导致脚本看到的失败次数是实际 1/10。确认网关日志配置里是否有 `sampling` / `sample_rate` 配置；若有采样，阈值必须按采样率换算或改查未采样的计数器指标（Prometheus `rate(http_requests_total{code="429"}[5m])`）。
- OTP 成功但时间戳重复：如误把 `otp_expires_at` 当 `otp_verified_at` 统计「一分钟内多次 OTP 验证成功」，会算出大量虚假的 TOTP 时间步重放——核对字段名用实际**验证通过时间**字段。

## 对应事件与日志字段

- **限流与锁定事件字段**：`event`（建议规范化为 `rate_limit_exceeded`、`account_locked`、`captcha_verify_failed`、`otp_challenge_created`、`otp_verify_failed` 等枚举值）、`limiter_name` / `rate_limit_rule_id`（触发哪条限流规则，用于区分是 10 次/分钟的登录限流还是全局 1000 次/秒的 QPS 兜底）、`limiter_window_sec`（计数窗口秒数）、`limiter_window_start`（当前窗口起点）、`limit_remaining`（剩余配额）、`status`（HTTP 状态码，限流拒绝通常为 `429`，部分应用自定义返回 `403` 或业务码 `4290` 需映射）、`retry_after`（`Retry-After` 响应头）、`lock_duration_sec`（账户锁定持续时长）、`unlock_at`（自动解锁时间）。
- **验证码校验字段**：
  - 业务侧：`captcha_provider`（`turnstile`/`recaptcha_v2`/`recaptcha_v3`/`custom`）、`captcha_token_present`（布尔，客户端是否带了 token；注意只记布尔和长度，不要把完整 captcha token 写进普通日志——token 有效期内可被重放！）、`captcha_expected` / `captcha_required`（该接口是否应强制验证码）、`captcha_verify_result`（`SUCCESS`/`FAILED`/`INVALID`/`SKIPPED`/`TIMEOUT`/`MISSING`）、`captcha_error_codes`（数组，如 `["timeout-or-duplicate"]`、`["invalid-input-response"]`）、`captcha_hostname`（校验响应返回的域名，比对是否等于业务允许域名 `<DOMAIN>`——攻击者拿**别的网站**合法获取的验证码 token 来打你的接口时，若服务端没校验返回的 `hostname` 字段，token 验签会通过！所以 `captcha_hostname` 不匹配是极重要的绕过信号）、`captcha_score`（reCAPTCHA v3 分值 0.0–1.0，越低越像机器人；按动作类型 `action` 字段核对——reCAPTCHA v3 token 绑定前端动作名，服务端应校验 `action` 是否匹配当前接口，若不校验则低危接口拿的高分 token 可拿去登录接口用）。
- **OTP 与账户关联字段**：`account_hash`（用户 ID 或规范化用户名加盐哈希）、`challenge_id_hash`（一次发码对应的挑战 ID 哈希）、`otp_channel`（`sms`/`email`/`totp`/`voice`/`push`）、`otp_verify_result`（`SUCCESS`/`MISMATCH`/`EXPIRED`/`TOO_MANY_ATTEMPTS`/`CHALLENGE_NOT_FOUND`/`LOCKED`）、`otp_attempt_count`（当前 challenge 已试错次数）、`otp_max_attempts`（允许上限）、`totp_time_step`（若专门防 TOTP 重放时服务端记录已成功消费的 RFC 6238 时间步序号整数，用于跨会话查重——不记具体 6 位数字）。
- **网络与客户端维度**：`peer_ip`（直连 TCP 对端 IP）、`client_ip`（可信代理链计算出的客户端 IP）、`xff_header_raw`（仅排查代理信任问题时短期开启采样记录原始 XFF 头，用于确认伪造——正常长期存储建议只存解析后的 `client_ip` 和 `xff_chain_length` 跳数）、`user_agent`、`device_hash` / `tls_fingerprint_hash`（JA4 等 TLS 客户端指纹，辅助把换 IP 不换 TLS 栈的脚本关联起来）、`session_id_hash`。
- **日志与编号占位**：无固定 Windows `<EVENT_ID>`（如部署在 Windows IIS 服务器上，IIS 日志 `sc-status=429`、应用自定义日志字段 `app_event_code`，映射 SIEM 时 `<EVENT_ID>` 写卡时核对）；离线日志文件 `<LOG_PATH>`，规则文件 `<RULE_PATH>`。

## 误报与调优

- **合法用户误输与家庭共享 IP**：正常用户偶尔输错 2–3 次短信验证码、在 5 分钟内点 2 次「重新发送」是常见行为。所以单账户 `otp_max_attempts=5` 的正常上限下，把 `OTP_BRUTE_FORCE_SPREAD` 默认阈值设在 15（而非 5）并观察 `distinct_challenges`：真实爆破者试新码必须申请新 challenge 或频繁刷同一码，正常人重发 1–2 次后要么输对要么放弃。按近 30 天历史数据算出「每账户 5 分钟 OTP 失败次数的 P99.9」再定阈值（例如 P99.9 是 6，则告警阈值设 12 留 2 倍余量）。
- **共享办公网络与运营商 CGNAT（单 IP 多账户误报）**：企业办公网、学校校园网、移动运营商 NAT 出口下，单 IP 1 小时内出现 50 个不同用户各失败 1 次登录是完全正常的。`PASSWORD_SPRAYING_PER_IP` 必须配合「平均每个账户失败次数」（`FailCount / DistinctAccounts`）：喷洒攻击的特征是**账户多而每个账户只试 1–3 次密码**，而 NAT 正常用户群是每个账户失败次数随机分布在 1–4 次且伴随大量成功登录（看同一 IP 的登录成功率是否接近正常基线）。两者同时看显著降低 CGNAT 误报。
- **安全扫描与授权渗透测试**：蓝队自己的漏扫器、WAF 回归测试与授权红队演练会触发大量 429 和验证码失败——将已报备的扫描源 IP 段加入临时白名单（带生效截止时间，到期自动失效，不要永久硬编码），并在交接记录写明时间窗。
- **验证码服务降级与容灾 fail-open**：网络抖动导致应用连不上验证码服务端（请求 `TIMEOUT`）时，部分业务允许 `captcha_verify_result=TIMEOUT` 时放行以保可用性。这类放行必须与「客户端没传 token」分开打标签（如 `captcha_fail_open_reason=provider_timeout`），否则既污染检测规则，又让真实绕过混在容灾流量里。监控指标里单独看「验证码服务超时率」，超时率突增本身是上游故障信号而非攻击。
- **密码重置/短信轰炸骚扰**：高频触发 OTP 发送（`OTP_CHALLENGE_RESEND_BURST`）除了防绕过试错，也防**短信轰炸骚扰受害者**（攻击者拿受害者手机号不停点获取验证码，消耗企业短信费用并骚扰用户）。这种场景攻击目标是 `account_hash` 或手机号，来源 IP 可能分散；调优方向是对「单目标手机号」和「单 IP 对不同手机号」两个方向分别计数告警，并检查「获取验证码」接口自身是否纳入了与登录接口同等强度的图形/行为验证码与限流。

## 来源与许可

来源：项目补写，参考 OWASP Cheat Sheets（Authentication Cheat Sheet、Multifactor Authentication Cheat Sheet、Credential Stuffing Prevention Cheat Sheet、Blocking Brute Force Attacks 相关防护与日志建议，https://cheatsheetseries.owasp.org/ ）、OWASP WSTG 认证测试（WSTG-ATHN 弱口令策略/认证测试与 CAPTCHA 相关测试思路）、Cloudflare Turnstile 官方服务端校验文档（https://developers.cloudflare.com/turnstile/get-started/server-side-validation/ ，错误码 `timeout-or-duplicate`、`invalid-input-response` 与 `hostname` 字段语义）、Google reCAPTCHA 服务端验证文档（`action`、`score` 与错误码，https://developers.google.com/recaptcha/docs/verify ）、RFC 6238 TOTP（https://www.rfc-editor.org/rfc/rfc6238.html ）、RFC 9110 HTTP 语义（`429` 状态码与 `Retry-After` 头，https://www.rfc-editor.org/rfc/rfc9110.html ）与库内 [Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md)。版本：OWASP ASVS / Cheat Sheets 当前发布版、RFC 9110（2022-06）、RFC 6238（2011-05，信息性标准稳定版）、Turnstile/reCAPTCHA 当前在线文档；取得时间 2026-12-24；许可：OWASP CC BY-SA 4.0，RFC 遵循 IETF Trust 版权条款，Cloudflare/Google 文档遵循各自站点版权许可（本卡未复制原文大段文本，仅引用字段与错误码事实），项目补写脚本与规则 MIT；适用条件：仅在自有/授权系统执行只读日志审计，不对外部站点进行验证码或 OTP 测试。

## 证据状态

证据状态：文档核对。脚本、KQL 与 Sigma 规则按公开语法静态核对，未在验证码/MFA 靶场实际发送请求验证告警命中，所有字段值与 IP 均为合成示例或文档网段。
