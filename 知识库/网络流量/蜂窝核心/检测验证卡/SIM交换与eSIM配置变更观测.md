# SIM 交换与 eSIM 配置变更观测（B-DEEP-045）

适用系统与版本：运营商 HLR/HSS/UDM 换卡工单、eSIM RSP（GSMA SGP.02/22/32，对照 SM-DP+/SM-DS/LPA 与 ES2+/ES9+/ES10 接口）、企业身份与 MFA 短信日志；离线分析 `python3` 3.10+、`jq` 1.6+、`rg` ｜ 权限与前提：仅对自有账号、企业自管身份日志与获书面授权的运营商侧脱敏记录做只读核对；不读写真实 SIM/eUICC、不接触运营商 RSP/OTA 平台、不对第三方账户发起换卡 ｜ 完整命令：见下文 `jq`/`rg` 与离线 Python 时间窗关联脚本 ｜ 预期输出或字段样例：`<MSISDN_HASH>`、`<IMSI_HASH>`、`<ICCID_HASH>`、`<EID_HASH>`、`<IMEI_HASH>`、`<PLMN>`、`<S_NSSAI>`、`profile_action`（download/install/delete）、`otp_deliver_result`、`mfa_sms_sent` 与 `sim_swap_ticket_id` 的合成记录 ｜ 失败或空结果判据：企业侧通常没有 HLR/HSS 换卡与 IMSI-IMEI 绑定日志，空结果属覆盖缺口而非「无换卡」；仅凭位置/PLMN 变化不能判 SIM 交换，须与换卡工单和用户带外确认核对 ｜ 对应事件与日志字段：运营商换卡/补卡工单、注册与鉴权日志、RSP ES2+/ES9+/ES10 事件、短信中心 CDR 与企业 MFA 审计字段；`<LOG_PATH>`、`<EVENT_ID>`、`<MSISDN_HASH>`（运营商原始事件号写卡时核对） ｜ 来源与许可：ETSI/3GPP/GSMA 条款按 osmocom/pysim 源码注释核对、库内机制长文（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-045`，蓝队侧补 `R-DEEP-043` 与 `R-AUDIT-10`；底层标识链与 RSP/OTA 接口见 [SIM/eSIM/RSP/OTA 机制](../机制长文/SIM_eSIM_RSP与OTA机制.md)，同目录 [核心网信令异常观测](../检测映射/核心网信令异常观测.md) 负责网元侧信令。本卡只做只读日志关联与基线设计，不含任何针对真实运营商或账户的换卡步骤。

## 适用系统与版本

- 覆盖三条日志面：运营商侧补卡/换卡工单与 HLR/HSS/UDM 绑定变更（IMSI/SUPI ↔ MSISDN、ICCID/EID、IMEI 注册）；eSIM RSP 侧 profile 下载/安装/删除与通知；企业侧短信 OTP 投递、MFA 与账号敏感操作日志。
- 机制口径以库内归档的 osmocom/pysim 提交 `05a49fe10572ac57e1a482d9d0c10300ed07ef44` 核对：UICC 内 `EF.IMSI`（FID `6f07`）、`EF.PLMNsel`、`EF.ACC`；USIM AID `a0000000871002`、ISIM AID `a0000000871004`；SGP.22 ES2+ `downloadOrder`/`confirmOrder`/`cancelOrder`/`releaseProfile`，ES9+ `InitiateAuthentication`/`GetBoundProfilePackage`/`HandleNotification`，ES10 本地 profile 管理；SGP.32 的 eIM/IPAe 与 ES10b。
- 标准原文（ETSI TS 102 221/225/31.115、3GPP TS 51.011、GSMA SGP.02/21/22/32）未归档，条款号按实现注释引用；运营商与企业日志字段名随系统而异，写卡时核对。
- 占位符：`<LOG_PATH>`、`<SIM_SWAP_LOG>`、`<RSP_LOG>`、`<MFA_LOG>`、`<OUT>`、`<MSISDN_HASH>`、`<IMSI_HASH>`、`<ICCID_HASH>`、`<EID_HASH>`、`<IMEI_HASH>`、`<PLMN>`、`<USER>`、`<EVENT_ID>`；示例仅使用文档网段与加盐哈希占位符，不写真实号码、IMSI、ICCID、EID 或密钥。

## 权限与前提

- 仅处理经授权脱敏的日志副本；所有标识先做加盐哈希再进入离线分析，不保存明文 MSISDN/IMSI/ICCID/EID/IMEI，不保存 OTA 密钥（KIC/KID/OPc）或激活码。
- 企业侧可独立核对 MFA 短信与账号操作；运营商侧绑定变更、RSP 事件需另获书面授权与合法调取流程，缺失时记为覆盖缺口。
- 与用户确认换卡冷静期、带外复核流程与漫游白名单；本卡不替代运营商实名核验或法务合规判断。

## 完整命令

```bash
# 0) 离线准备：确认日志文件存在并只列字段名（不打印标识明文值）
head -n 1 <SIM_SWAP_LOG> <RSP_LOG> <MFA_LOG> 2>/dev/null

# 1) 换卡工单与绑定变更摘要（字段按目标脱敏模板调整，仅统计与列时间）
rg -n -i 'sim_swap|profile_(download|install|delete)|imsi_change|binding_change' <SIM_SWAP_LOG> \
  | cut -c1-200 | head -n 100

# 2) eSIM RSP 接口事件计数（ES2+/ES9+/ES10）
rg -o 'es2plus/(downloadOrder|confirmOrder|cancelOrder|releaseProfile)|es9plus/(getBoundProfilePackage|handleNotification)|es10[a-b]?' <RSP_LOG> \
  | sort | uniq -c | sort -rn

# 3) MFA 短信与敏感操作时间线（仅输出时间戳、事件类型与哈希标识）
jq -r '[.ts, .event_type, (.msisdn_hash // "<MSISDN_HASH>"), (.user_hash // "<USER>"), (.result // "")] | @tsv' <MFA_LOG> \
  | sort | head -n 100
```

参数就地说明：`head -n 1` 先看字段名再写解析逻辑；`rg -n -i` 不区分大小写检索事件关键字，`cut -c1-200` 防止长记录带出敏感值；`rg -o | sort | uniq -c` 只输出接口路径计数；`jq -r ... @tsv` 取脱敏字段组成时间线，缺字段时输出占位符。

```bash
# 4) 离线时间窗关联：换卡/绑定变更与 MFA 短信、账号敏感操作对齐（合成 JSONL 输入，不联网）
python3 - <SIM_SWAP_LOG> <RSP_LOG> <MFA_LOG> <OUT> <<'PY'
import json, sys
from datetime import datetime, timedelta

swap_path, rsp_path, mfa_path, out_path = sys.argv[1:5]
WINDOW = timedelta(minutes=30)

def load(path):
    rows = []
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # 非 JSON 行按解析缺口跳过，不静默当作事件不存在
    return rows

def ts(row):
    for key in ('ts', 'timestamp', 'event_time'):
        if key in row:
            try:
                return datetime.fromisoformat(str(row[key]).replace('Z', '+00:00'))
            except ValueError:
                return None
    return None

def hashed(row, *keys):
    for k in keys:
        if row.get(k):
            return row[k]
    return '<UNKNOWN_HASH>'

swaps = []
for r in load(swap_path) + load(rsp_path):
    kinds = {'sim_swap', 'profile_install', 'profile_delete', 'binding_change'}
    if str(r.get('event_type', '')).lower() in kinds or str(r.get('action', '')).lower() in kinds:
        t = ts(r)
        if t:
            swaps.append((t, hashed(r, 'msisdn_hash', 'imsi_hash', 'iccid_hash', 'eid_hash'), r))

mfa = [(t, r) for r in load(mfa_path) if (t := ts(r)) is not None]
alerts = []
for t, ident, ev in swaps:
    nearby = [m for mt, m in mfa if abs(mt - t) <= WINDOW]
    otp_sent = [m for m in nearby if str(m.get('event_type', '')).lower() in {'mfa_sms_sent', 'otp_sms_sent'}]
    sensitive = [m for m in nearby if str(m.get('event_type', '')).lower() in {'account_recovery', 'password_reset', 'bind_change', 'login_success'}]
    if otp_sent or sensitive:
        alerts.append({
            'ts': t.isoformat(), 'identity_hash': ident,
            'swap_event': ev.get('event_type') or ev.get('action'),
            'ticket_id': ev.get('sim_swap_ticket_id', '<NO_TICKET>'),
            'otp_sms_count': len(otp_sent),
            'sensitive_actions': sorted({str(m.get('event_type')) for m in sensitive}),
        })

with open(out_path, 'w', encoding='utf-8') as out:
    for a in alerts:
        out.write(json.dumps(a, ensure_ascii=False) + '\n')
print(f'swap_events={len(swaps)} correlation_alerts={len(alerts)} -> {out_path}')
PY
```

参数就地说明：`WINDOW=30 分钟` 为可调整的换卡前后关联窗口（覆盖常见 OTP 与找回流程）；`load()` 只解析 JSONL 并跳过非 JSON 行；`hashed()` 优先取脱敏哈希字段，缺失时写 `<UNKNOWN_HASH>`，不输出明文标识；`abs(mt - t) <= WINDOW` 用绝对时间窗同时覆盖换卡前后，避免只查换卡后才看到事前钓鱼导致的 OTP；`ticket_id` 缺失时记 `<NO_TICKET>` 作为核查线索而非直接告警定论。

## 预期输出或字段样例

MFA 时间线合成样例：

```text
2026-12-24T10:01:00+00:00	mfa_sms_sent	<MSISDN_HASH>	<USER>	delivered
2026-12-24T10:04:00+00:00	password_reset	<MSISDN_HASH>	<USER>	success
```

关联告警合成样例：

```json
{"ts": "2026-12-24T10:00:00+00:00", "identity_hash": "<MSISDN_HASH>", "swap_event": "sim_swap", "ticket_id": "<TICKET_ID>", "otp_sms_count": 1, "sensitive_actions": ["password_reset"]}
```

字段口径（合成值，字段命名按目标系统核对）：

| 观测面 | 字段 | 说明 |
| --- | --- | --- |
| 补卡/换卡工单 | `sim_swap_ticket_id`、`request_time`、`channel`、`id_verification_result`、`operator`、`msisdn_hash`、`old_iccid_hash`、`new_iccid_hash`、`old_imsi_hash`、`new_imsi_hash` | 与实名核验与工单系统对照，确认是否授权 |
| 网络注册与绑定 | `imsi_hash`/`supi_hash`、`msisdn_hash`、`imei_hash`、`plmn`、`registration_time`、`auth_result`、`sms_routing_target`、`voice_routing_target` | 短时间跨 IMEI/PLMN 注册、旧卡鉴权失败、短信与语音投递目标切换 |
| eSIM RSP | `eid_hash`、`iccid_hash`、`profile_action`（`downloadOrder`/`confirmOrder`/`releaseProfile`/`install`/`delete`）、`sm_dp_addr`、`lpa_id`、`notification_status` | 区分授权 profile 下载/删除与异常批量操作；不保存激活码 |
| 短信与语音中断 | `cdr_id`、`direction`、`src_hash`、`dst_hash`、`deliver_status`、`smsc_time`、`call_setup_result`、`interruption_duration_s` | 换卡窗内短信/语音中断与恢复时间，用于和用户申诉对齐 |
| 企业 MFA 与账号 | `user_hash`、`mfa_sms_sent`、`otp_deliver_result`、`login_success`、`password_reset`、`bind_change`、`step_up_verified`、`ticket_id` | 与换卡窗对齐，识别短信 OTP 作为唯一第二因子的高风险路径 |

## 失败或空结果判据

- 企业侧缺少 `<SIM_SWAP_LOG>`/`<RSP_LOG>`：`correlation_alerts=0` 只代表无本地可关联数据，不能写成「无 SIM 交换」；需向运营商或身份提供方申请合法脱敏记录并标注覆盖缺口。
- 日志未脱敏或字段为明文号码/IMSI：停止分析，先按组织数据保护要求做加盐哈希与访问控制，不允许把明文标识写入报告或仓库。
- `ts()` 返回 `None` 导致事件被跳过：检查时间字段命名与时区（UTC/本地时间混用会把窗口错位数小时）；统一转 UTC 后重跑。
- 换卡工单存在但无 MFA 短信：可能是 OTP 走应用内推送或语音验证码，需补查推送/语音通道日志，不能据此排除账号风险。
- 出现 `ticket_id=<NO_TICKET>` 或 `id_verification_result` 非通过：作为优先复核线索，但仍需带外确认，不直接判为账户已接管。
- 终端换机、双卡切换、eSIM 试验、国际漫游与运营商网络维护都会造成 IMEI/PLMN/注册变化；单靠位置或 PLMN 变化不构成 SIM 交换证据。

## 对应事件与日志字段

- 运营商事件号（补卡受理、HLR/HSS 用户数据修改、位置更新、短信投递 CDR）因厂商与版本差异大，**写卡时核对**；卡本卡统一以 `<EVENT_ID>` 占位，不用虚构数字。
- 脱敏标识统一 `<MSISDN_HASH>`、`<IMSI_HASH>`、`<ICCID_HASH>`、`<EID_HASH>`、`<IMEI_HASH>`；日志路径 `<LOG_PATH>`、`<SIM_SWAP_LOG>`、`<RSP_LOG>`、`<MFA_LOG>`、`<OUT>`。
- 业务侧优先核对 `step_up_verified`、`auth_time`、`amr`/`acr`（SSO 认证强度）与带外确认记录；若 MFA 仅依赖短信 OTP，则在换卡窗内把「短信 OTP + 找回/改绑/登录」标为高风险组合。

## 规则方向与误报对照

- 规则方向：
  1. 高风险组合：授权或异常换卡/profile 变更时间窗 ±30 分钟内，出现 `mfa_sms_sent` 且后续 `password_reset`/`bind_change`/`login_success`，且缺少 `step_up_verified` 或带外确认；按 `<MSISDN_HASH>` 聚合，输出工单号供人工复核。
  2. 绑定漂移：同一 `msisdn_hash` 在短时间内关联多个 `imei_hash`/`iccid_hash`/`imsi_hash`，且伴随旧卡鉴权失败与短信投递目标切换。
  3. eSIM 配置异常：同一 `eid_hash` 出现非维护窗口的 `releaseProfile`/`delete` 或来自非常规 `sm_dp_addr` 的 `downloadOrder`。
  4. 无工单变更：绑定变更或 RSP 删除事件缺少对应 `sim_swap_ticket_id`，升级为复核队列而不是自动封禁。
- 误报与调优：
  - 合法补卡、携号转网、eSIM 换机、运营商核心网割接与测试卡批量发放会触发同类事件；以工单、维护窗口与用户带外确认作为白名单依据。
  - 国际漫游下 PLMN 与注册小区频繁变化，但 `iccid_hash`/`imsi_hash` 与 `eid_hash` 不变；把「标识变更」与「位置变更」分开判定，可显著降低漫游误报。
  - 时间窗 30 分钟按组织 OTP 有效期与找回流程调整；跨时区日志必须先统一 UTC。
  - 仅以短信 OTP 作为唯一第二因子的业务应优先改造为应用内推送、硬件安全密钥或通行密钥，并设置换卡后冷静期；本卡不提供针对真实运营商或账户的操作方法。

## 来源与许可

- 来源：库内 [SIM/eSIM/RSP/OTA 机制](../机制长文/SIM_eSIM_RSP与OTA机制.md)（静态摘录），其上游为 osmocom/pysim 提交 `05a49fe10572ac57e1a482d9d0c10300ed07ef44`（GPL-2.0-or-later，<https://github.com/osmocom/pysim>，库内 [上游原文/README.md](../上游原文/README.md)，取得 2026-12-24）；引用 ETSI TS 102 221/225/31.115、3GPP TS 51.011、ISO/IEC 7816-4 与 GSMA SGP.02/21/22/32 条款号按 pysim 源码注释核对，标准原文未归档。
- 许可：上游源码独立归档并遵守 GPL-2.0-or-later；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于自有账号及获书面授权的脱敏日志只读关联；不读写真实 SIM/eUICC、不接触运营商 RSP/OTA 平台、不保存明文标识与 OTA 密钥；合规与账户处置以组织流程为准。

## 证据状态

证据状态：文档核对。字段与接口口径对照库内 pysim 源码与机制长文核对；未连接运营商系统、未读取真实 SIM/eUICC、未运行真实日志样本，脚本仅按合成 JSONL 结构推演。
