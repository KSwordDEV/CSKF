# 登录、密码重置与 MFA 绕过/ATO 检测链

适用系统与版本：Web/移动 App 账户认证体系（自建账号密码登录、SSO/OIDC/OAuth2、密码重置流程、多因素认证 TOTP/短信/Push/WebAuthn）与 SSO 身份提供方审计日志、应用会话/令牌审计日志；离线 Python 3.10+ 时间线关联与 KQL 查询 ｜ 权限与前提：只读访问认证审计、密码重置审计、MFA 因子变更审计与会话/刷新令牌审计日志；需定义正常用户基线（历史常用国家/ASN/设备）与「敏感操作需要近期 MFA（step-up）」的业务规则；日志严禁记录明文密码、完整重置 token、明文 OTP 或完整 refresh token（只记其不可逆哈希或内部 token ID）｜ 完整命令：见下文「完整命令」（离线 Python 四阶段 ATO 时间线检测脚本、KQL 会话关联查询、隔离验证与证据记录清单）｜ 预期输出或字段样例：同一 `account_hash` 在窗口内依次出现 `login.failure` 突发 → 新 ASN/设备 `login.success` → 非 step-up 保护的 `mfa.method.added` 或 `password.reset.completed` → `refresh_token` 跨 IP 复用或高风险业务操作（见下文合成时间线）｜ 失败或空结果判据：各事件分散在不同系统日志且缺少 `account_hash` 统一关联键、token 哈希未一致归一（带前缀/加盐不一致）、新地区 GeoIP 误判或企业 VPN 出口变化、无 step-up 记录字段时无法区分「没要求 MFA」与「日志漏记」（见下文）｜ 对应事件与日志字段：`event_type`、`account_hash`、`session_id_hash`、`refresh_token_id_hash`、`idp_sid`、`ip`、`asn`、`geo_country`、`device_id_hash`、`user_agent_family`、`auth_method`、`mfa_factor_type`、`mfa_result`、`step_up_verified`、`mfa_verified_at`、`token_family_id`、`client_id`、`redirect_uri_host`；无固定 Windows `<EVENT_ID>`，日志文件路径 `<LOG_PATH>`、规则路径 `<RULE_PATH>`、隔离验证原始输出目录占位 `work/`（不在正式文档写本机路径）｜ 来源与许可：OWASP Authentication / Credential Stuffing / Session Management / Forgot Password Cheat Sheets 与 OWASP WSTG 认证测试、RFC 9700（OAuth 2.0 Security Best Current Practice），取得时间 2026-12-24；OWASP CC BY-SA 4.0、RFC 遵循 IETF Trust 条款，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AUDIT-06`。上游攻击链前置观测见 [限流验证码OTP绕过检测.md](限流验证码OTP绕过检测.md)，密码重置与账户恢复机制见 [../登录与恢复/README.md](../登录与恢复/README.md)，账户接管机制材料见 [../登录与账户接管/README.md](../登录与账户接管/README.md)，多因素认证细节见 [../多因素认证/README.md](../多因素认证/README.md)。

## 适用系统与版本

- **ATO（Account Takeover，账户接管）** 很少表现为一个孤立事件：单独看一次「登录成功」或一次「修改绑定邮箱」往往都是正常用户行为。可靠检测来自**跨阶段时间线关联**。典型接管链路包含四段中若干段：
  1. **凭据/挑战阶段**：撞库或密码喷洒（同来源多账户 `login.failure`）、定向爆破或 MFA Push 轰炸（短时间多次 `mfa.push` 被拒/超时后一次接受），或直接利用泄露 Cookie/Session Token 跳过密码阶段。
  2. **进入账户阶段**：`auth.login.success`（密码 + MFA 通过）或 SSO `sso.token.issued` 成功，但来源 `asn`/`geo_country`/`device_id_hash` 与该账户近 30 天历史基线显著偏离（新设备、新国家、新 ASN、代理/VPN 出口特征），且距离上一次失败突发时间很近。
  3. **持久化与防夺回阶段（ATO 最标志性的一环）**：攻击者登录成功后立刻修改长期控制点——`mfa.method.added`（给自己加一个 TOTP/passkey）、`mfa.method.removed`（删掉受害者原 MFA 因子）、`auth.email.changed`（改绑定邮箱）、`auth.phone.changed`（改绑定手机号）、`auth.password.changed` / `auth.password.reset.completed`（改密码），或创建长期凭据 `oauth.grant.created`（授予陌生 OAuth client 长期 scope）、`api_key.created`。若这些敏感变更发生在**没有近期 MFA step-up 验证**（或仅靠当前 session 就完成 MFA 因子替换）的情况下，置信度大幅提升。
  4. **变现/资产操作与令牌复用阶段**：修改收款账户/提现地址、导出数据、创建高权限分享链接、批量下单/转账；或同一会话/刷新令牌家族（`refresh_token_id_hash` / `token_family_id`）在极短时间内从两个地理跨度很大或 ASN 完全不同的 IP 交替使用（token 被窃取后攻击者与受害者同时在线使用，Refresh Token Rotation 检测到旧 token 重放时通常会作废整族会话，应用审计里常出现 `refresh_token_reuse_detected` 或 `token_family_revoked` 事件——这是非常强的会话盗用信号！）。
- **密码重置流单独关注的两类滥用**：
  - **重置请求枚举/轰炸**：对大量账户调 `password_reset.requested`（用户名/邮箱枚举常表现为对不存在账户也返回 200，但后端审计事件里 `account_exists=false`——该字段只在内网安全审计记录，不能返回给客户端），或对同一目标邮箱高频发重置邮件骚扰。
  - **重置 token 异常消费**：同一 `reset_token_id_hash` 被使用 ≥ 2 次（一次成功改密后第二次又被消费说明一次性失效逻辑缺失）；或 `password.reset.completed` 在 `password_reset.requested` 之前发生（`requested_at` 晚于 `completed_at` 或找不到对应申请记录——直接拿 token 接口尝试或内部接口绕过）；重置链接中的 token 出现在代理 URL 访问日志 query 字段里被二次利用（防御要求见安全提示，检测上关注 `Referer` 把带 token 的 URL 泄露给第三方分析脚本域）。

## 权限与前提

- 只读边界：Python 脚本只读取导出的 JSONL 事件文件 `<LOG_PATH>`；SQL/KQL 仅做只读查询。不得在生产系统用真实用户账号模拟改密或修改 MFA 因子。隔离环境验证见下文第 3 节。
- 敏感数据纪律：
  - 任何检测平台**不得**把 `password_reset_token`、`otp_code`、`password`、原始 `refresh_token` 写进索引。需要跨日志关联 token 时，在产生日志的位置就做 HMAC-SHA256（带服务端固定盐）存 `reset_token_id_hash` / `refresh_token_id_hash`，并确保同一 token 在不同服务（API 服务与 SSO 服务）里哈希算法和盐一致，否则两边哈希对不上。
  - 特别注意网关默认日志会记录完整 `request_uri`（含 `?token=...` 或 `/reset/<TOKEN>` 路径段）：若访问日志里含有完整重置 token，这本身是**需要整改的安全日志泄露点**，应在网关日志格式里做 query 参数脱敏或只记路由模板。本卡脚本不使用 URL 里的原始 token 做匹配，只使用脱敏哈希字段。
- 占位符：`<LOG_PATH>`（合并后的认证事件 JSONL 文件路径）、`<RULE_PATH>`（检测脚本或规则 YAML 路径）、`<USER>`（账户标识占位，正文示例用 `uhash_1024` 等合成值）、`<DOMAIN>`、`<TARGET_IP>`（示例用文档网段 `192.0.2.x`/`198.51.100.x`/`203.0.113.x`）、`<EVENT_ID>`（SIEM 自定义告警事件编号占位）、`<START_TIME>`/`<END_TIME>`。

## 完整命令

### 1. 离线 Python 四阶段时间线关联脚本（含 Step-up MFA 新鲜度核对）

保存为 `ato_chain_audit.py`，运行：
`python ato_chain_audit.py <LOG_PATH>`

输入为单文件 JSONL，每行一条认证/会话/账户变更事件，脚本按 `(account_hash, 时间戳)` 排序后做窗口状态关联，输出每个可疑链路的完整事件证据链（按时间排列的事件列表）。

```python
import collections
import json
import sys
from datetime import datetime

LOG_PATH = sys.argv[1]

FAIL_BURST_N = 8          # 同账户 10 分钟内失败次数达到该值记为凭据/挑战异常前置
FAIL_BURST_WIN = 600
CHAIN_WIN = 3600          # 前置异常后 1 小时内发生的登录成功纳入链路
SENSITIVE_WIN = 3600      # 登录成功后 1 小时内发生的持久化变更纳入链路
STEPUP_MAX_AGE = 600      # 敏感操作要求 10 分钟内完成过 MFA 验证（业务规则示例，按自家策略改）

PERSIST_EVENTS = {
    'mfa.method.added', 'mfa.method.removed', 'auth.email.changed', 'auth.phone.changed',
    'auth.password.changed', 'auth.password.reset.completed',
    'api_key.created', 'oauth.grant.created', 'payout.method.changed'
}


def to_sec(s):
    if not s:
        return None
    s = str(s).replace('Z', '+00:00')
    try:
        return datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


by_acct = collections.defaultdict(list)
skip = 0
with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            skip += 1
            continue
        t = to_sec(r.get('time'))
        acct = r.get('account_hash') or r.get('user_id')
        if t is None or not acct:
            skip += 1
            continue
        r['_t'] = t
        by_acct[acct].append(r)

for lst in by_acct.values():
    lst.sort(key=lambda x: x['_t'])

chains = []
for acct, lst in by_acct.items():
    # 以「登录成功」事件为唯一主锚点（避免前置 N 次失败各做一次起点而重复输出 N 条同一链）
    logins = [x for x in lst if x.get('event_type') == 'auth.login.success']
    for lg in logins:
        # 登录时刻向前回看 10 分钟统计失败突发（同时兼容密码失败与 MFA 挑战失败）
        fails = [
            x for x in lst
            if 0 <= lg['_t'] - x['_t'] <= FAIL_BURST_WIN
            and x.get('event_type') in ('auth.login.failure', 'auth.mfa.failure')
        ]
        has_fail_burst = len(fails) >= FAIL_BURST_N
        suspicious_login = has_fail_burst or lg.get('new_device') is True or lg.get('new_country') is True or lg.get('new_asn') is True
        if not suspicious_login:
            continue

        # 登录后 SENSITIVE_WIN 内发生的所有持久化变更统一归入这一次可疑登录（聚合而非逐条刷屏）
        persist_list = [
            s for s in lst
            if 0 <= s['_t'] - lg['_t'] <= SENSITIVE_WIN and s.get('event_type') in PERSIST_EVENTS
        ]
        for s in persist_list:
            # 在该账户事件里找该敏感操作之前 STEPUP_MAX_AGE 秒内的 mfa.success（优先匹配 session_id_hash 一致者）
            recent_mfa = [
                m for m in lst
                if 0 <= s['_t'] - m['_t'] <= STEPUP_MAX_AGE
                and m.get('event_type') == 'auth.mfa.success'
                and (not s.get('session_id_hash') or m.get('session_id_hash') == s.get('session_id_hash'))
            ]
            stepup_flag = s.get('step_up_verified')  # 若应用显式记录了本次敏感操作做了 step-up，优先采信应用字段
            s['_no_stepup'] = (stepup_flag is False) or (stepup_flag is None and not recent_mfa)

        if not persist_list:
            continue

        post_risk = [
            p for p in lst
            if 0 <= p['_t'] - lg['_t'] <= 7200
            and (p.get('event_type') in ('payout.method.changed', 'auth.session.created', 'high_risk_action.executed', 'refresh_token.reuse_detected', 'token_family.revoked')
                 or p.get('risk_level') == 'high')
        ]
        no_stepup_any = any(s['_no_stepup'] for s in persist_list)
        severity = 'high' if no_stepup_any else 'medium'
        chains.append({
            'severity': severity, 'account_hash': acct,
            'stage1_fail_count_in_10m': len(fails) if has_fail_burst else 0,
            'login_time': lg.get('time'), 'login_ip': lg.get('ip'), 'login_asn': lg.get('asn'),
            'new_device': lg.get('new_device'), 'new_country': lg.get('new_country'),
            'persist_event': persist_list[0].get('event_type'),
            'persist_time': persist_list[0].get('time'),
            'all_persist_events_in_1h': [s.get('event_type') for s in persist_list],
            'no_stepup_mfa_within_10m': no_stepup_any,
            'mfa_method_or_change': persist_list[0].get('mfa_factor_type') or persist_list[0].get('change_summary') or '',
            'post_high_risk_events': [p.get('event_type') for p in post_risk[:5]],
            'trace_ids': [x.get('trace_id') for x in [lg, persist_list[0]] if x.get('trace_id')]
        })

# 独立强信号：refresh token / 会话令牌重放或令牌族作废事件（不依赖前面的窗口链）
for acct, lst in by_acct.items():
    for r in lst:
        if r.get('event_type') in ('refresh_token.reuse_detected', 'token_family.revoked', 'session.concurrent_ip_anomaly'):
            chains.append({
                'severity': 'high', 'account_hash': acct, 'standalone_signal': r.get('event_type'),
                'time': r.get('time'), 'ip': r.get('ip'), 'prev_ip': r.get('previous_ip'),
                'session_id_hash': r.get('session_id_hash'), 'token_family_id': r.get('token_family_id')
            })

for c in chains:
    print(json.dumps(c, ensure_ascii=False))
print(json.dumps({'summary': {'accounts': len(by_acct), 'chains_or_signals': len(chains), 'skipped': skip}}, ensure_ascii=False), file=sys.stderr)
```

参数就地说明：脚本以 `auth.login.success` 为唯一主锚点向前回算 10 分钟失败数（所以前置 N 次失败只会合并进这一次登录的 `stage1_fail_count_in_10m` 计数，不会按每个失败事件各发一条链），并把这次登录后 1 小时内的所有持久化变更汇总到 `all_persist_events_in_1h` 列表里，避免「换手机连续删旧 TOTP、加新 TOTP、改邮箱」连刷 4 条独立告警。脚本对 step-up 的判断优先看 `step_up_verified`（应用层在完成敏感操作时写入的「本次操作是否经过近期 MFA 重新确认」布尔字段）——这比离线猜「前 10 分钟内有没有一条 `auth.mfa.success`」准确，因为同一个用户可能刚好在另一个标签页登录过别的会话。如果没有这个字段，脚本退回按 `session_id_hash` 匹配前 10 分钟内的 `auth.mfa.success`；若 `session_id_hash` 也没有（脚本条件 `not s.get('session_id_hash')` 为真），则放宽到同账户任意 MFA 成功——这会在「用户 A 设备刚做 MFA，攻击者会话 B 改 MFA 因子」场景漏报无 step-up，所以**建议生产优先推动应用写入 `step_up_verified` 字段**。

### 2. KQL 会话关联与刷新令牌复用查询

```kusto
// AuthAuditLogs 字段按实际表结构替换：time_utc(datetime), event_type(string), account_hash(string), session_id_hash(string), ip(string), asn(string), step_up_verified(bool)
let Lookback = 7d;
let PersistEvents = dynamic(["mfa.method.added","mfa.method.removed","auth.email.changed","auth.phone.changed","auth.password.changed","password.reset.completed","oauth.grant.created"]);
let Base = AuthAuditLogs | where TimeGenerated > ago(Lookback);
// 敏感持久化变更前 10 分钟无同会话 MFA 成功，或应用显式记录 step_up_verified == false
Base
| where event_type in (PersistEvents)
| project TimeGenerated, account_hash, session_id_hash, PersistType = event_type, step_up_verified, ip
| join kind=leftouter (
    Base
    | where event_type == "auth.mfa.success"
    | project session_id_hash, MfaTime = TimeGenerated
) on session_id_hash
| extend MfaDeltaMin = datetime_diff('minute', TimeGenerated, MfaTime)
| summarize LastMfaMinAgo = min(MfaDeltaMin) by TimeGenerated, account_hash, session_id_hash, PersistType, step_up_verified, ip
| where (step_up_verified == false)
    or (isnull(step_up_verified) and (isnull(LastMfaMinAgo) or LastMfaMinAgo > 10 or LastMfaMinAgo < 0))
| extend Reason = "SensitiveChangeWithoutRecentStepUp"
```

参数就地说明：上面 KQL 把左表敏感事件的 `TimeGenerated` 与右表 `MfaTime` 关联（右表用 `project session_id_hash, MfaTime = TimeGenerated` 把右表时间列改名，避免 `join` 后左表 `TimeGenerated` 被覆盖或产生同名歧义）。`step_up_verified` 为布尔列时判空直接用 `isnull(step_up_verified)`（KQL 的 `isempty()` 主要用于字符串/动态数组，对布尔列直接写 `isnull` 更稳）。左表按 `TimeGenerated, account_hash, session_id_hash, PersistType, step_up_verified, ip` 分组取 `min(MfaDeltaMin)` 时，若同一会话有多条 MFA 成功，`min` 取到的是最靠近当前时刻之前的正值（`datetime_diff('minute', TimeGenerated, MfaTime)` 中 `MfaTime` 越接近当前时间值越小；若需排除晚于当前时间的 MFA 误匹配，可在 join 后先 `where isnull(MfaTime) or MfaTime <= TimeGenerated` 再 summarize——上式已用 `LastMfaMinAgo < 0` 把「最近一条在未来」的场景判为非有效近期 MFA，语义一致）。

### 3. 隔离授权环境验证步骤与证据记录清单

在没有真实靶场执行前，本卡证据状态保持 `文档核对`。若用户在隔离测试环境授权验证，按以下最小步骤做（**主动改 MFA/密码测试只用专门创建的测试账户 `test_ato_01` 等，绝不用真人账户**）：

1. **确认环境快照与授权范围**：记录测试环境应用版本/git commit、身份认证服务版本、时区（建议容器与宿主统一 UTC）、审计开关配置（确认 `password_reset.*`、`mfa.*`、`session.*` 事件均落盘）、测试账户初始 MFA 因子数与恢复码备份方式。
2. **合成日志零风险预验证（默认首选）**：直接用文本编辑器写出覆盖正例与负例的 JSONL（正例：新 IP 登录 → 无 step-up 加 TOTP；负例：正常老设备登录 → 先 `auth.mfa.success` 再 `mfa.method.added` 带 `step_up_verified: true`）喂给本卡第 1 节脚本。预期：正例输出 `severity=high` 且 `no_stepup_mfa_within_10m=true`，负例不输出 `high` 告警。保存命令、退出码（`echo $?` 或 PowerShell `$LASTEXITCODE`）与 stdout/stderr 到 `work/20261223-orchestrator/` 下本任务子目录。
3. **授权测试环境实跑（可选，需用户明确提供环境）**：
   - 测试账户登录测试环境 Web 界面，正常完成一次密码重置与 MFA 绑定，导出该时间窗的原始审计 JSON 日志，确认字段名与脚本期望一致。
   - 在测试环境管理员后台将测试账户加入「高风险模拟标签」（若平台支持），或在测试脚本里只用只读 API 拉取审计日志后喂给 Python 脚本（**不要**在生产或共享测试环境调用真实短信通道发大量短信）。
   - 保存环境快照信息、命令原文、退出码、原始日志（放 `work/`，不进正式检查卡正文）、告警命中 JSON 与时间戳。
4. **清理与回滚**：实跑产生的测试会话全部注销（调用登出或撤销测试账户 refresh token）、删除测试用 MFA 因子、恢复测试账户初始绑定邮箱与密码、删除沙箱测试文件。回滚完成后核对测试账户状态与初始快照一致，并在结果文件写明证据状态变为 `靶场实测`（只有确实在隔离环境跑过并有原始输出保存时才能改标 `靶场实测`）。

## 预期输出或字段样例

以下为合成 JSONL 事件序列（说明字段名与取值形态；全部时间按 UTC ISO 8601，IP 为文档网段）：

| 时间（UTC） | `event_type` | `account_hash` | `session_id_hash` | `ip` / `asn` | 其他关键字段 |
| --- | --- | --- | --- | --- | --- |
| 05:00:00 | `auth.login.failure` | `uhash_1024` | `s_a1` | `198.51.100.23` / AS64496 | `reason="BAD_PASSWORD"` |
| 05:00:12 – 05:01:30 | `auth.login.failure` ×7 | `uhash_1024` | `s_a2..s_a8` | 多个代理 IP | 10 分钟内合计 8 次失败 |
| 05:01:40 | `auth.login.success` | `uhash_1024` | `s_new9` | `203.0.113.66` / AS64500 | `new_device=true, new_country=true, new_asn=true` |
| 05:03:05 | `mfa.method.added` | `uhash_1024` | `s_new9` | `203.0.113.66` | `mfa_factor_type="TOTP"`, `step_up_verified=false` |
| 05:03:30 | `mfa.method.removed` | `uhash_1024` | `s_new9` | `203.0.113.66` | 删除原 MFA 因子（第二条变更脚本合并不另发主告警，原始事件仍在） |
| 05:20:00 | `refresh_token.reuse_detected` | `uhash_1024` | `s_new9` | `198.51.100.23` | `previous_ip="203.0.113.66"`, `token_family_id="tf_77"` |

脚本对上述序列预期输出（节选合成）：
```json
{"severity": "high", "account_hash": "uhash_1024", "stage1_fail_count_in_10m": 8, "login_time": "2026-12-24T05:01:40Z", "login_ip": "203.0.113.66", "login_asn": "AS64500", "new_device": true, "new_country": true, "persist_event": "mfa.method.added", "persist_time": "2026-12-24T05:03:05Z", "all_persist_events_in_1h": ["mfa.method.added", "mfa.method.removed"], "no_stepup_mfa_within_10m": true, "mfa_method_or_change": "TOTP", "post_high_risk_events": ["refresh_token.reuse_detected"], "trace_ids": []}
{"severity": "high", "account_hash": "uhash_1024", "standalone_signal": "refresh_token.reuse_detected", "time": "2026-12-24T05:20:00Z", "ip": "198.51.100.23", "prev_ip": "203.0.113.66", "session_id_hash": "s_new9", "token_family_id": "tf_77"}
```

字段说明：GeoIP 字段（`geo_country`、`asn`、`new_country`、`new_asn`）必须由可信 GeoIP 库（如 MaxMind GeoLite2/GeoIP2，按购买版本）在日志采集或应用侧写入——ASN 号和归属机构名比城市名稳定得多（GeoIP 城市级定位误差可达几十公里甚至跨省，国家/ASN 相对可靠但移动网络出口仍可能跨省注册地）。

## 失败或空结果判据

- 脚本输出 `chains_or_signals: 0` 且 `accounts` 数远小于预期或 `skipped` 很大：
  - 字段名不一致：检查日志中账户 ID 是否叫 `userId`、`uid`、`sub`（OIDC JWT 主题字段常叫 `sub`）或 `principal_id`——脚本只认 `account_hash` 或 `user_id`，读到别的字段名 `acct` 为 `None` 导致整行被跳过！导入前先用转换管道把 `userId`/`sub` 统一映射成 `account_hash`。
  - 时间字段不一致：事件时间叫 `@timestamp` 或 `timestamp`（Elastic 常见 `@timestamp`），脚本只读 `r.get('time')`，结果全部 `to_sec(None)` 被跳过。先用 `sed`/Python 把 `@timestamp` 键改名成 `time`，或在脚本第 40 行改成 `r.get('time') or r.get('@timestamp') or r.get('timestamp')`。
  - 正负样本测试：用第 3 节的合成正负 JSONL 自测脚本本身；合成样本能出告警而真实导出为空时，优先查字段映射，而不是直接结论「业务无风险」。
- KQL 报 `join` 列名冲突或类型错误：`on session_id_hash` 要求左右两边列类型一致（都是 `string`）；若一边是 `dynamic` 类型先用 `tostring()` 转换。`LastMfaMinAgo` 计算若 `MfaTime` 为 null（leftouter 没匹配到 MFA 记录时右表列补 null），`datetime_diff('minute', TimeGenerated, null)` 返回 null，`isnull(LastMfaMinAgo)` 分支正好捕获它，符合预期。
- 敏感操作明明发生了但 `no_stepup_mfa_within_10m` 全为 `false`（即全被认为做过 step-up）：
  - 用户刚登录时默认完成过一次 MFA，接着 3 分钟内在同一 session 改绑定邮箱——如果业务设计本来就是「登录时的 MFA 在 10 分钟内可复用于敏感操作」（step-up 窗口=登录后 10 分钟宽限），那这属于**业务策略允许的宽限窗口**，不是攻击漏检，告警阈值需与业务确认合理宽限期（例如高敏操作要求 step-up 距操作不超过 5 分钟且必须在改密/改邮箱**动作发起后**重新验证，而不是复用登录时的 MFA——`mfa_verified_at` 早于本次 session 的 `auth.login.success` 时尤其要警惕，代表拿的是旧认证级别会话）。
- `auth.password.reset.requested` 与 `completed` 关联不上：重置申请事件按邮箱/手机号记录，而完成事件在改密后才关联 `user_id`，两边缺统一 `request_id` / `reset_ticket_hash`——用 `reset_token_id_hash`（申请时生成的 token 哈希与完成时提交的 token 哈希一致）做关联，或时间窗内按账户聚合。若连 token 哈希也没记，只能按同一目标邮箱哈希 + 时间先后做弱关联。

## 对应事件与日志字段

- **认证与 SSO 事件字段**：
  - `event_type`（统一命名枚举）：`auth.login.attempt` / `auth.login.success` / `auth.login.failure`、`sso.token.issued`、`auth.mfa.challenge.sent`、`auth.mfa.success`、`auth.mfa.failure`（或 `mfa.push.approved`/`mfa.push.denied`/`mfa.push.timeout`——Push 拒绝次数单独统计比笼统 failure 更能识别 MFA 疲劳轰炸，攻击者狂发 Push 直到用户嫌烦点「批准」）、`auth.session.created` / `auth.session.revoked` / `auth.logout`。
  - 主体与上下文：`account_hash` / `user_id`（内部稳定 ID 的哈希或脱敏形式；不要用经常改的用户名当唯一键）、`username_normalized`（若合规允许记小写用户名，评估隐私）、`session_id_hash`（Cookie session ID 的哈希）、`auth_time`（原始认证发生时间，OIDC ID Token 里 `auth_time` claim 可用来判断 SSO 是「刚交互认证」还是「复用旧 SSO session 静默签发 token」——OIDC `max_age` 参数正是控制这个的！日志里若记 `max_age_requested` 与 `id_token_auth_time` 可核查应用是否正确要求重新认证）、`auth_method`（`password`/`sso_oidc`/`passkey`/`magic_link`/`refresh_token_exchange`）、`mfa_factor_type`（`totp`/`sms`/`push`/`webauthn`/`recovery_code`）、`step_up_verified`（布尔）与 `mfa_verified_at`（最近一次 MFA 通过时间）。
  - 网络与设备上下文：`ip` / `source_ip`、`peer_ip`、`asn`（如 `AS64496`）、`geo_country`（ISO 3166-1 两位国家码如 `CN`、`US`——示例国家码仅作字段格式说明）、`user_agent` 解析后的 `ua_family`/`os_family`（比完整 UA 字符串更适合做「新设备」基线，完整 UA 带版本号升级会变）、`device_id_hash`（服务端生成并写入长期 Cookie 的设备标识哈希，比 UA 可靠但用户清 Cookie 后会变新）、`risk_score`（风控引擎原始分，如有）。
- **密码重置事件字段**：`password_reset.requested`（含 `account_hash`、`account_exists`——仅服务端安全审计可见字段，切勿外显给前端防枚举、`reset_channel`=`email`/`sms`/`link`、`reset_token_id_hash`）、`password_reset.completed`（`reset_token_id_hash` 或会话内直接改密标志、`prev_session_revoked`——改密成功后是否撤销了其他所有会话的标记！若改密后 `other_sessions_revoked=false`，攻击者已持有的旧会话不会被踢下线，蓝队看到攻击者会话在受害者改密后仍继续活动要能解释这一现象）。
- **MFA 因子与持久化变更字段**：`mfa.method.added` / `mfa.method.removed`（含 `mfa_factor_type`、被操作因子的 `factor_id_hash`、剩余因子数 `remaining_factors_count`——当 `remaining_factors_count` 降到 0 或攻击者删光旧因子只留自己新加的因子时风险最高）、`auth.email.changed` / `auth.phone.changed`（只记变更前后值的哈希或域名部分如邮箱域 `example.com` 是否从企业域变成匿名临时邮箱域 `tempmail.invalid`，不要明文记新邮箱全文）、`oauth.grant.created`（`client_id`——OAuth 客户端 ID，`scope` 列表，尤其含 `offline_access` 长期离线刷新权限的 scope！攻击者恶意 OAuth 授权拿到 `refresh_token` 后，改密码都未必能让 OAuth refresh token 失效，所以 `client_id` 是否在已审批应用清单外是关键字段）、`api_key.created`（`api_key_id_hash`、权限 scope、过期时间 `expires_at`）。
- **令牌复用与家族撤销字段**：`refresh_token_id_hash`（当前 refresh token 哈希）、`token_family_id`（Refresh Token Rotation 把同一授权链上换发的一串 refresh token 归为同一 family）、`reuse_detected`（旧 token 被第二次使用布尔）、`previous_ip`（同一 `token_family_id` 上一次使用 IP）、`idp_sid`（IdP 会话标识符 claim，用于跨应用关联同一 SSO 登录会话）。
- **事件与路径占位**：Web/应用日志无固定 Windows `<EVENT_ID>`（映射到 SIEM 本地事件或 Windows 应用事件日志时 `<EVENT_ID>` 写卡时核对实际 Provider 与编号）；原始日志文件占位 `<LOG_PATH>`、规则路径 `<RULE_PATH>`。

## 误报与调优

- **用户出差、换手机与家庭宽带 IP 动态变化**：`new_country`/`new_asn`/`new_device` 三个里单独命中一个极其常见（出差、换运营商 WiFi、iOS Safari ITP 清理 Cookie 导致 `device_id_hash` 变化）。因此本卡脚本把单独新设备登录的持久化变更在无 step-up 时归为告警重点，而把**前置失败突发 + 新环境登录 + 无 step-up 持久化变更**组合作为高置信链；正常换手机场景用户通常记得密码、不会先失败 8 次、且会主动在账户设置里完成 step-up 验证。若用户对安全产品习惯差、不换邮箱只换手机，多出的正常操作应进「用户本人确认（自服务确认邮件链接点确认）」基线：若改绑定邮箱触发了发送到**旧邮箱**的确认链接且用户在确认后才生效，在 `email_change_confirmed_via_old_channel=true` 时降级——攻击者若已控制当前会话但拿不到旧邮箱，很多此类变更会卡在待确认状态（待确认状态记 `auth.email.change.pending` 而非 `changed`，区分事件状态！）。
- **企业 VPN、零信任网关与代理商代运营**：企业 VPN 出口 ASN 固定但与员工家庭宽带 ASN 不同，大量员工早上 9 点打开 VPN 会同时出现「新 ASN 登录」——对企业出口 IP 段/ASN 建立组织网络白名单（仅对白名单 IP 关闭 `new_asn` 弱信号，**不要**对白名单内跳过 `step_up_verified=false` 强信号，因为 VPN 只能证明进了内网不证明没中木马）。客服/代运营/外包人员代客户操作账户：`actor_account_hash`（实际操作者）与 `subject_account_hash`（被操作客户）要区分！代运营后台常见「impersonation 模拟登录」事件 `admin.impersonate.login`，将这类有正式审批工单关联（`ticket_id` 存在且非空）的模拟会话与真实外部 ATO 分开。
- **SSO 会话复用造成「没有 MFA 日志但用户觉得安全」**：用户通过公司 IdP 静默 SSO 登录应用，应用端只看到 `sso.token.issued` 而**看不到 IdP 侧的密码/MFA 过程**！如果审计只接入了应用日志而没接 IdP（如 Entra ID / Okta / Keycloak 等）的登录日志，会出现「应用层全程没有 auth.mfa.success」导致 `no_stepup_mfa_within_10m` 误报——对接 SSO 的应用必须同时采集 IdP 侧登录/认证上下文（`acr`/`amr` claim，如 `amr` 包含 `pwd`+`otp` 或 `hwk`）才能判断用户真实认证强度。上线规则前检查该应用日志里 `amr`/`acr`/`mfa_verified_at` 字段的填充率（填充率 < 50% 时先补埋点，不要直接开高危告警）。
- **告警分级与抑制**：同一 `account_hash` 在 2 小时内同一 `session_id_hash` 的多条敏感操作合并成一张告警工单（列出全部变更时间线），不要每个 API 请求发一封邮件；一旦用户执行了「全部会话下线 + 改密 + 重新绑定 MFA」的恢复动作（`account.recovery.completed`）且之后 24 小时无异常，关闭该链并归档证据。规则调优回归用历史已确认 ATO 事件集 + 历史正常换机/出差用户事件集回放对比误报率。

## 来源与许可

来源：项目补写，参考 OWASP Cheat Sheets（Authentication Cheat Sheet、Session Management Cheat Sheet、Forgot Password Cheat Sheet、Multifactor Authentication Cheat Sheet，https://cheatsheetseries.owasp.org/ ）、OWASP WSTG 认证与会话测试章节（WSTG-ATHN / WSTG-SESS）、RFC 9700《Best Current Practice for OAuth 2.0 Security》（https://www.rfc-editor.org/rfc/rfc9700.html ，refresh token rotation 与重放检测撤销 token family 的安全建议）、OpenID Connect Core 1.0 规范（`auth_time`、`acr`、`amr`、`max_age` 与 `id_token` 声明语义，https://openid.net/specs/openid-connect-core-1_0.html ）。版本：OWASP Cheat Sheets 当前发布版、RFC 9700（2025-01 发布 BCP 120）、OIDC Core 1.0 incorporating errata set 2（或最新 errata 版）；取得时间 2026-12-24；许可：OWASP 材料 CC BY-SA 4.0，RFC 遵循 IETF Trust Legal Provisions，OpenID Foundation 规范遵循其各自许可（本卡仅引用标准字段名与机制概念补写，未复制原文段落），项目补写脚本与正文 MIT；适用条件：仅在自有/授权环境读取脱敏审计日志做检测与验证，禁止记录或测试明文口令/OTP/token，测试账户操作须有明确回滚与清理。

## 证据状态

证据状态：文档核对。离线脚本与 KQL 按语法静态核对，未在隔离认证靶场执行真实登录、改密或 MFA 变更验证；第 3 节实跑步骤留作授权环境执行指引，所有时间线、IP、账户与 token 字段样例均为合成值。
