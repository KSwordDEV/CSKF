# 短信诈骗与 VoLTE 异常观测（B-DEEP-046）

适用系统与版本：短信网关/SMSC 与 CDR、企业短信平台、IMS/VoLTE 的 P-CSCF/S-CSCF 与 SIP 日志（对照 RFC 3261/3310/3711/5764 与 Asterisk 20.9.3 PJSIP）；离线分析 `jq` 1.6+、`rg`、`tshark` 4.x、`python3` 3.10+ ｜ 权限与前提：仅对自有网关、企业短信审计与授权隔离靶场抓包做只读核对；不接真实运营商 IMS、不读取短信正文内容、不对第三方 SIP 系统扫描或注册 ｜ 完整命令：见下文 `jq`/`rg`/`tshark` 与离线 Python 聚合脚本 ｜ 预期输出或字段样例：`caller_hash`/`callee_hash`、`shortcode`、`sender_id`、`deliver_status`、`smsc_route`、`register_count`、`invite_count`、`status_code`、`call_id`、`cseq`、`otp_challenge_id_hash`、`otp_replay_count` 的合成记录 ｜ 失败或空结果判据：默认 CDR 不含短码签名与投递回执时，空结果属覆盖缺口；Zeek 默认不启用 SIP 分析器或 SIP over TLS 未解密时 `sip.log` 为空，不等于无 SIP 异常；企业短信日志常不含主被叫国际路由，需与网关侧对齐 ｜ 对应事件与日志字段：短信网关/CDR 的 `submit_time`/`deliver_status`/`shortcode`/`route`，SIP 的 `REGISTER`/`INVITE`/`401`/`407`/`From`/`To`/`Call-ID`/`CSeq`/`Contact`/`User-Agent`/`P-Asserted-Identity`，SDP 的 `m=` 与 `crypto`/`fingerprint`；`<LOG_PATH>`、`<PCAP_FILE>`、`<EVENT_ID>`（厂商事件号写卡时核对） ｜ 来源与许可：IETF RFC 3261/3310/3711/5764 归档原文、3GPP TS 23.228/24.229 条款引用、库内机制长文（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-046`，关联 `R-DEEP-043/20` 与 `R-AUDIT-65`；协议与观测基础见 [IMS/VoLTE 与 SIP 注册呼叫](../机制长文/IMS_VoLTE与SIP注册呼叫.md) 与 [Asterisk PJSIP 与 WebRTC 媒体配置](../代码卡/Asterisk_PJSIP与WebRTC媒体配置.md)。本卡只做只读字段观测与规则方向设计，不含真实诈骗短信内容、真实号码或针对第三方 SIP 系统的操作。

## 适用系统与版本

- 短信面：企业短信网关提交记录与 SMSC/CDR 投递回执，关注主被叫（脱敏哈希）、短码/签名（`shortcode`/`sender_id`）、投递状态（`deliver_status`）、路由（`smsc_route`）、OTP 挑战标识与重放。
- 语音面：IMS/VoLTE 注册与呼叫信令（SIP REGISTER/INVITE、401/407 挑战、Call-ID/CSeq、Contact、Via、P-Asserted-Identity）与媒体协商（SDP `m=` 行、SRTP `crypto`、DTLS-SRTP `fingerprint`）；Zeek `sip.log` 常见字段为方法、URI、请求 From/To、状态码、User-Agent，实际字段名以本机 Zeek 版本脚本为准。
- 标准口径：RFC 3261（SIP 注册/呼叫/摘要认证）、RFC 3310（HTTP Digest AKA）、RFC 3711（SRTP 重放窗口至少 64）、RFC 5764（DTLS-SRTP 与 `fingerprint`）；3GPP TS 23.228/24.229 仅条款引用，QCI/5QI 具体取值写卡时核对 TS 23.203/23.501。
- 占位符：`<LOG_PATH>`、`<CDR_LOG>`、`<SIP_LOG>`、`<PCAP_FILE>`、`<OUT>`、`<SIP_DOMAIN>`、`<SHORTCODE>`、`<CALLER_HASH>`、`<CALLEE_HASH>`、`<USER>`、`<OTP_CHALLENGE_ID_HASH>`；示例仅用文档网段 `192.0.2.0/24`、`2001:db8::/32` 与合成哈希。

## 权限与前提

- 仅处理脱敏日志与自有/授权 pcap；不读取或留存短信正文、通话录音、明文号码与 OTP 明文，只保留哈希标识与计数。
- 短信平台侧若无国际路由与回执字段，需与网关/CDR 侧按时间窗关联；跨系统时间先统一 UTC。
- 不向真实号码发送探测短信、不向不授权 SIP 域发送 REGISTER/OPTIONS/INVITE。

## 完整命令

```bash
# 0) 核对字段模板（只看首行字段名，不打印用户标识明文）
head -n 1 <CDR_LOG> <SIP_LOG> 2>/dev/null

# 1) 短信投递状态与短码/路由分布（合成 JSONL 字段，按实际模板调整）
jq -r '[.ts, (.submit_type // ""), (.shortcode // ""), (.sender_id // ""), (.deliver_status // ""), (.smsc_route // ""), (.caller_hash // "<CALLER_HASH>")] | @tsv' <CDR_LOG> \
  | sort | uniq -c | sort -rn | head -n 40

# 2) 异常国际路由与投递失败计数（只输出计数与汇总，不输出正文）
rg -c '"smsc_route":"intl-' <CDR_LOG>
rg -c '"deliver_status":"(failed|rejected|expired)"' <CDR_LOG>

# 3) SIP 注册/呼叫频次与状态码分布（Zeek sip.log 或网关 CSV 字段按版本核对）
rg -o 'REGISTER|INVITE|OPTIONS|401|407|403|404|480|486|503' <SIP_LOG> \
  | sort | uniq -c | sort -rn
```

参数就地说明：`head -n 1` 确认字段名；`jq -r ... @tsv` 取脱敏字段组合后 `uniq -c` 统计分布；`rg -c` 只输出行数计数，避免回显明文；`rg -o | sort | uniq -c` 统计 SIP 方法/状态码频次。日志字段命名随厂商变化，上述键名为合成口径，写卡时核对。

```bash
# 4) 离线 SIP 抓包字段抽取（仅已授权 pcap；默认端口 5060/5061）
tshark -r <PCAP_FILE> -Y "sip" \
  -T fields -e frame.time_relative -e ip.src -e ip.dst -e sip.Method -e sip.Status-Code \
  -e sip.Call-ID -e sip.CSeq.sequence_number -e sip.from.user -e sip.to.user \
  | head -n 60

# 5) 离线聚合：OTP 重放、注册频次与 VoLTE SDP 降级线索（合成 JSONL 输入）
python3 - <CDR_LOG> <SIP_LOG> <OUT> <<'PY'
import json, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta

cdr_path, sip_path, out_path = sys.argv[1:4]
WINDOW = timedelta(minutes=10)

def load(path):
    for line in open(path, encoding='utf-8', errors='replace'):
        line = line.strip()
        if line:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue

def ts(row):
    for k in ('ts', 'timestamp', 'event_time'):
        if k in row:
            try:
                return datetime.fromisoformat(str(row[k]).replace('Z', '+00:00'))
            except ValueError:
                return None
    return None

findings = []
# OTP 投递与重放：同一挑战标识在短窗内多次投递或多次验证尝试
by_challenge = defaultdict(list)
for r in load(cdr_path):
    cid = r.get('otp_challenge_id_hash')
    t = ts(r)
    if cid and t:
        by_challenge[cid].append((t, r))
for cid, items in by_challenge.items():
    items.sort(key=lambda x: x[0])
    bursts = 0
    for i, (t, _) in enumerate(items):
        window = [x for x in items[i:] if x[0] - t <= WINDOW]
        bursts = max(bursts, len(window))
    if bursts >= 3:
        findings.append({'rule': 'otp_delivery_burst', 'challenge_hash': cid, 'count_in_10m': bursts})

# 注册/呼叫频次按脱敏源 IP 与时间桶聚合
buckets = defaultdict(Counter)
for r in load(sip_path):
    t = ts(r)
    if not t:
        continue
    key = (str(r.get('src_ip_hash', '<UNKNOWN>')), t.strftime('%Y-%m-%dT%H:%M'))
    buckets[key][str(r.get('method', r.get('event_type', '')))] += 1
for (src, bucket), counts in buckets.items():
    if counts.get('REGISTER', 0) >= 20 or counts.get('INVITE', 0) >= 30:
        findings.append({'rule': 'sip_signaling_rate', 'src_ip_hash': src, 'bucket': bucket, 'counts': dict(counts)})

with open(out_path, 'w', encoding='utf-8') as out:
    for f in findings:
        out.write(json.dumps(f, ensure_ascii=False) + '\n')
print(f'findings={len(findings)} -> {out_path}')
PY
```

参数就地说明：`tshark -Y "sip"` 仅显示 SIP 帧，`-e` 抽取方法、状态码与 Call-ID/CSeq 等字段（字段名以本机 `tshark -G fields | grep ^sip\.` 核对）；Python 脚本中 `WINDOW=10 分钟` 与阈值 `REGISTER>=20`/`INVITE>=30` 为可调整初始基线；`by_challenge` 只按脱敏挑战标识聚合，不接触 OTP 明文；缺失 `ts` 的行跳过并记录为解析缺口。

## 预期输出或字段样例

短信网关/CDR 合成样例：

```text
2026-12-24T10:00:00+00:00  otp  <SHORTCODE>  <SENDER_ID>  delivered  dom-<ROUTE>  <CALLER_HASH>
2026-12-24T10:00:05+00:00  mt   <SHORTCODE>  <SENDER_ID>  rejected   intl-<ROUTE>  <CALLER_HASH>
```

SIP `tshark` 抽取合成样例：

```text
frame.time_relative  ip.src       ip.dst       sip.Method  sip.Status-Code  sip.Call-ID
0.000000             192.0.2.30   192.0.2.31   REGISTER                     <CALL_ID>
0.012000             192.0.2.31   192.0.2.30               401              <CALL_ID>
```

聚合输出合成样例：

```json
{"rule": "otp_delivery_burst", "challenge_hash": "<OTP_CHALLENGE_ID_HASH>", "count_in_10m": 4}
{"rule": "sip_signaling_rate", "src_ip_hash": "<SRC_IP_HASH>", "bucket": "2026-12-24T10:00", "counts": {"REGISTER": 24}}
```

字段口径（合成值，按目标系统核对）：

| 观测面 | 字段 | 检测用途 |
| --- | --- | --- |
| 短信提交与投递 | `submit_time`、`deliver_time`、`submit_type`、`caller_hash`、`callee_hash`、`shortcode`、`sender_id`、`content_category`、`deliver_status`、`smsc_route`、`error_code` | 短码/签名伪装、异常国际路由、批量投递失败与投递状态突变；不读正文 |
| OTP 与业务绑定 | `otp_challenge_id_hash`、`otp_verify_result`、`otp_resend_count`、`mfa_sms_sent`、`step_up_verified`、`request_src_ip_hash` | 同挑战短时重放、跨挑战爆破扩散、验证码未校验却业务成功 |
| SIP 注册 | `method=REGISTER`、`status_code`（401/407/403/200）、`From`/`To`、`Contact`、`Via`、`Call-ID`、`CSeq`、`User-Agent`、`Security-Verify` | 注册频次异常、401/407 挑战失败率、Contact 突变与认证身份不一致 |
| VoLTE 呼叫与媒体 | `method=INVITE`、`P-Asserted-Identity`、`SDP m=`、`rtpmap`（AMR/AMR-WB）、`crypto`、`fingerprint`、`QCI/5QI`（写卡时核对） | 异常国际路由呼叫、呼叫频次、SRTP/DTLS-SRTP 降级为明文 RTP |
| 网关与网元日志 | 时间戳、源/目的 IP、`register_binding`、`auth_result`、`route_policy`、`sip.log` 字段与 `<EVENT_ID>`（写卡时核对） | 与 CDR 时间窗对齐，区分网元维护与信令异常 |

## 失败或空结果判据

- `<CDR_LOG>` 缺少 `shortcode`/`sender_id`/`smsc_route`/`deliver_status`：仅能做投递计数，不能判定短码签名伪装或国际路由异常；记为采集缺口并补接网关字段。
- `<SIP_LOG>` 为空：先确认 Zeek 是否加载 SIP 分析器、抓包是否覆盖 SIP 端口（5060/5061 或自定义端口）；SIP over TLS 未解密时无应用层字段，不能判「无异常注册」。
- `tshark -Y "sip"` 无输出：核对解码端口与 `tshark -G fields | grep ^sip\.`；SIP over TLS 需解密或改用网元侧日志。
- `findings=0`：仅说明所用阈值下无命中，注册刷新、多设备绑定与正常 OTP 重发可能落在阈值内；需按用户/终端基线调整，不可直接当安全结论。
- 日志混用本地时间与 UTC 会造成 10 分钟窗口错位；统一时区后重跑。
- 呼叫转移、多段振铃、合法 OPTIONS 能力探测、运营商网间互联流量与 NAT 重绑定都会产生同类特征；不得凭单一高频计数定论。

## 对应事件与日志字段

- 短信与语音网关事件号、SMSC CDR 格式与 CSCF 日志模板因厂商/版本差异大，**写卡时核对**；本卡统一以 `<EVENT_ID>` 占位，不虚构事件号。
- 归档路径占位符：`<LOG_PATH>`、`<CDR_LOG>`、`<SIP_LOG>`、`<PCAP_FILE>`、`<OUT>`；标识仅保存 `<CALLER_HASH>`、`<CALLEE_HASH>`、`<OTP_CHALLENGE_ID_HASH>`、`<CALL_ID>` 与 `<USER>`。
- 业务侧关联字段见 [SIM 交换与 eSIM 配置变更观测](../../蜂窝核心/检测验证卡/SIM交换与eSIM配置变更观测.md) 与 `R-AUDIT-65` 对应身份审计口径；ATT&CK technique ID 写卡时核对。

## 规则方向与误报对照

- 规则方向：
  1. 短信诈骗/钓鱼投递特征：同一 `<CALLER_HASH>` 或 `<SHORTCODE>` 在短窗内对大量不同 `<CALLEE_HASH>` 投递且 `deliver_status` 与 `smsc_route`（尤其非常规国际路由）偏离基线；与签名/短码白名单和申诉工单关联。
  2. OTP 短信重放：同一 `otp_challenge_id_hash` 在 10 分钟内投递/验证次数超阈值，或 `otp_verify_result` 多次失败后仍出现业务成功；标注为账号接管线索而非自动化拦截依据。
  3. VoLTE/SIP 注册异常：同一脱敏源 IP 或 AoR 的 REGISTER 频次、401/407 挑战失败率、`Contact` 绑定数量突变；`Security-Verify` 与 `Security-Server` 不一致按 TS 24.229 属潜在中间人线索。
  4. 呼叫与国际路由异常：INVITE 频次、异常国际路由占比、`P-Asserted-Identity` 与认证身份不一致、SDP 协商缺少 `crypto`/`fingerprint`（降级为明文 RTP）。
- 误报与调优：
  - 营销通知、验证码批量下发、节假日业务高峰与运营商割接会造成短信量与路由分布突增，应按业务类型、时段与签约短码白名单分层设基线。
  - 正常 REGISTER 周期性刷新、多设备绑定、NAT 重绑定、UDP 重传与 401/407 首次挑战属常态；先用终端/用户基线过滤，再看失败率与 Contact 变化组合。
  - 媒体面 SRTP 密文本身不是异常，只有协商降级或认证/重放失败才是观测点；非标准端口与非加密 TLS 段需单列覆盖缺口。
  - 本卡**未采集真实短信/CDR/SIP 日志、未运行规则命中验证**；上线前须在授权靶场用合成正负样本回归并核对 ATT&CK ID。

## 来源与许可

- 来源：库内 [IMS/VoLTE 与 SIP 注册呼叫](../机制长文/IMS_VoLTE与SIP注册呼叫.md)（静态摘录）及其归档 IETF RFC 3261（2002-06）、RFC 3310（2002-09）、RFC 3711（2004-03）、RFC 5764（2010-05），IETF Trust Legal Provisions / BCP 78，见 [上游原文/RFC/](../机制长文/上游原文/RFC/rfc3261.txt) 与 [SHA256SUMS.txt](../机制长文/上游原文/SHA256SUMS.txt)；3GPP TS 23.228/24.229 条款引用（原文未归档）；Asterisk 20.9.3 PJSIP 配置对照见 [配置拆解代码卡](../代码卡/Asterisk_PJSIP与WebRTC媒体配置.md)。取得时间：2026-12-24。
- 许可：RFC 原文按其条款独立归档，不并入自写内容；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于自有网关、企业短信与授权隔离 IMS/VoLTE 靶场的只读日志观测与规则设计；不接真实运营商 IMS、不读取短信正文或通话内容、不对第三方 SIP 系统探测。

## 证据状态

证据状态：文档核对。字段基于归档 RFC 与库内机制长文核对；未连接短信网关或 IMS、未采集真实 CDR/SIP 日志、未运行规则命中验证。
