# CDE 日志与检测映射（B-DEEP-111）

适用系统与版本：PCI-DSS v4.0.1 持卡人数据环境（CDE）分段边界、HSM/密钥管理、支付应用与数据库、堡垒机与集中日志平台（设备与版本按现场核对） ｜ 权限与前提：只读核对分段配置、脱敏日志与告警规则；不修改防火墙/隔离策略、不查询真实 PAN 与交易明细、不执行支付交易测试 ｜ 完整命令：见 `## 完整命令`（`jq` 规范化脱敏支付日志、`rg` 只读筛选 CDE 边界事件、离线 Python 分段与 PAN 掩码/规则初筛） ｜ 预期输出或字段样例：五元组与策略 ID、`<PAN_TOKEN>` 掩码校验、`partition_id`/`key_handle` 操作、边界拒绝与异常出向计数、12 个月留存与 3 个月即时分析结论 ｜ 失败或空结果判据：CDE 资产清单与数据流图缺失时无法确定分段边界；日志无原始时间或时区不统一时无法对齐跨设备事件；不存在某类告警不等于无风险，须先核对采集覆盖与规则启用状态 ｜ 对应事件与日志字段：防火墙/VPN/IDS `<EVENT_ID>` 与五元组、HSM 操作字段、支付应用 PAN 掩码与交易结果、堡垒机会话与命令审计；`<LOG_PATH>`、`<EVENT_ID>`、`<PAN_TOKEN>`、`<CDE_SEGMENT_ID>`（厂商事件号写卡时核对） ｜ 来源与许可：PCI-DSS v4.0.1 要求 1/3/6/10/11/12.10 公开结构、库内 [HSM与PCI-DSS4.0检查卡](../检查卡/HSM与PCI-DSS4.0.md)；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-111`，细化 `B-CRY-07`，衔接 AWS PCI-DSS 12.10 通报条目；HSM 与 PCI-DSS 合规自查见 [HSM与PCI-DSS4.0](../检查卡/HSM与PCI-DSS4.0.md)。本卡仅记录日志字段与规则方向，不写真实 PAN、凭据或主机信息。

## 适用系统与版本

- CDE 分段与日志源：边界防火墙/路由器/IDS-IPS/VPN、CDE 内支付应用与数据库、HSM 与密钥管理、堡垒机与运维终端、集中日志/SIEM；按 PCI-DSS 要求 1 维护网络分段与数据流图，要求 10 覆盖全部 CDE 系统审计日志。
- 字段主轴：时间（带时区）、来源设备/日志通道、五元组（`src_ip`/`src_port`/`dst_ip`/`dst_port`/`protocol`）、策略 ID 与动作、身份（`user_id`/`role`/`session_id`）、对象（`key_handle`/`db_table`/`<PAN_TOKEN>`）、结果（`action`/`result_code`）、工单与维护窗口。
- 脱敏与留存：PAN 只允许掩码（常见最多前 6 后 4）或令牌 `<PAN_TOKEN>`；PIN/Track2/CVV 禁止入日志；审计日志历史至少 12 个月、最近 3 个月可立即分析（按 PCI-DSS v4.0 要求 10 核对具体子项）。
- 占位符：`<LOG_PATH>`、`<CDE_JSONL>`、`<CDE_SEGMENT_ID>`、`<POLICY_ID>`、`<EVENT_ID>`、`<PAN_TOKEN>`、`<KEY_HANDLE>`、`<USER_ID>`、`<TICKET_ID>`、`<OUT>`、`<HOSTNAME>`、`<TARGET_IP>`。

## 权限与前提

- 只读边界：只读取脱敏日志、分段清单与策略只读导出；不修改分段或阻断规则，不直接查询支付数据库明文 PAN。
- 授权与脱敏：分析在隔离分析机进行；发现明文 PAN 只记规则名与条数，不复制原始值；输出一律占位符化。
- 前提：取得批准的数据流图与 CDE 资产清单、日志源覆盖表、NTP 同步状态、12 个月留存与 12.10 事件响应/通报流程台账。

## 完整命令

```bash
# 1) 只读筛选 CDE 边界与密钥/特权线索（输入为已脱敏导出的日志）
rg -n -i -e 'DENY|DROP|REJECT|ALLOW' -e 'key|partition|unwrap|import' -e 'ssh|rdp|bastion|sudo' <LOG_PATH> 2>/dev/null | head -n 60 > <EVID_DIR>/cde_extract.txt

# 2) 脱敏支付日志规范化：不输出可能含 PAN 的 message 原文
jq -r 'select(.cde_segment_id=="<CDE_SEGMENT_ID>") |
  [.time, .source_device, .src_ip, .dst_ip, .dst_port, .protocol, .policy_id, .action, .user_id, .pan_token, .result_code] | @tsv' <CDE_JSONL> | head -n 60
```

参数就地说明：`rg -n -i` 按行只读筛选边界策略与特权操作；`jq` 只输出结构化字段与 `<PAN_TOKEN>`，不输出自由文本 `message`（可能含 PAN）；字段名按现场日志平台映射替换。

```bash
# 3) 离线规则初筛与 PAN 掩码/留存核对（输入脱敏 JSONL）
python3 - <CDE_JSONL> <LOG_TTL_MONTHS> <OUT> <<'PY'
import calendar, json, re, sys
from collections import Counter
from datetime import datetime, timezone

path, months, out_path = sys.argv[1:4]
months = int(months)
times, hits = [], Counter()
mask = re.compile(r'\b\d{6}\*{2,}\d{4}\b')
plain = re.compile(r'\b\d{13,19}\b')
with open(path, encoding='utf-8') as fh:
    for line in fh:
        if not line.strip():
            continue
        r = json.loads(line)
        try:
            dt = datetime.fromisoformat(str(r.get('time','')).replace('Z','+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            times.append(dt.astimezone(timezone.utc))
        except ValueError:
            continue
        text = json.dumps(r, ensure_ascii=False)
        if plain.search(mask.sub('', text)):
            hits['possible_plaintext_pan'] += 1
        if r.get('direction') == 'egress' and r.get('action') in ('ALLOW', 'PERMIT') and r.get('dst_zone') not in ('CDE', '<APPROVED_ZONE>'):
            hits['cde_unexpected_egress'] += 1
        if r.get('operation') in ('unwrap', 'import', 'delete_key') and not r.get('ticket_id'):
            hits['key_operation_without_ticket'] += 1
        if r.get('result_code') not in ('0', 'OK', None):
            hits['auth_or_operation_failure'] += 1
times.sort()
retention = {}
if times:
    latest = times[-1]
    idx = latest.year*12 + (latest.month-1) - months
    y, m = divmod(idx, 12); m += 1
    cutoff = latest.replace(year=y, month=m, day=min(latest.day, calendar.monthrange(y, m)[1]))
    retention = {'earliest_utc': times[0].isoformat(), 'latest_utc': latest.isoformat(),
                 'required_cutoff_utc': cutoff.isoformat(), 'covers_required_months': times[0] <= cutoff}
else:
    retention = {'error': 'no_parseable_time'}
result = {'hits': dict(hits), 'retention': retention, 'records': len(times)}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
print(json.dumps(result, ensure_ascii=False))
PY
```

参数就地说明：`possible_plaintext_pan` 先剔除合规掩码再匹配长数字，命中只计数；`cde_unexpected_egress` 依据 `<CDE_SEGMENT_ID>` 与批准目的区判断异常出向；`key_operation_without_ticket` 检查 HSM 敏感操作是否有 `<TICKET_ID>`；保留期按 12 个自然月核对（PCI-DSS 要求 10 的具体子项写卡时核对）。

## 预期输出或字段样例

脱敏 CDE 日志合成样例：

```json
{"time": "2026-12-24T02:15:03Z", "cde_segment_id": "<CDE_SEGMENT_ID>", "source_device": "<HOSTNAME>", "src_ip": "<TARGET_IP>", "dst_ip": "<TARGET_IP>", "dst_port": 443, "protocol": "TCP", "policy_id": "<POLICY_ID>", "action": "ALLOW", "direction": "egress", "dst_zone": "CDE", "user_id": "<USER_ID>", "pan_token": "<PAN_TOKEN>", "operation": "decrypt", "key_handle": "<KEY_HANDLE>", "ticket_id": "<TICKET_ID>", "result_code": "0"}
```

初筛合成输出：

```json
{"hits": {"cde_unexpected_egress": 2, "key_operation_without_ticket": 1, "auth_or_operation_failure": 14}, "retention": {"earliest_utc": "2025-12-20T00:00:00+00:00", "latest_utc": "2026-12-24T00:00:00+00:00", "required_cutoff_utc": "2025-12-24T00:00:00+00:00", "covers_required_months": true}, "records": 245000}
```

## 失败或空结果判据

- `hits` 全为 0：先核对日志源覆盖、字段名映射与 `<CDE_SEGMENT_ID>` 标记是否存在；空结果不等于 CDE 无异常。
- `covers_required_months=false`：核对 SIEM 索引生命周期与冷存储恢复流程；按 PCI-DSS 要求 10 的 12 个月历史与最近 3 个月即时分析口径核对。
- `possible_plaintext_pan` 命中：按 PCI-DSS 要求 3/10 登记合规缺陷；结合字段名与 Luhn 校验排除订单号等长数字误命中，不回显卡号。
- 分段清单缺失：无法判断 `dst_zone` 与 `<CDE_SEGMENT_ID>` 正确性时，先补全批准的数据流图与资产清单，不据单条日志判定「分段失效」。
- 厂商事件号差异：防火墙、HSM、数据库事件号写卡时核对，本卡保留 `<EVENT_ID>` 占位。

## 对应事件与日志字段

| CDE 日志域 | `<EVENT_ID>` / 类型 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| 边界防火墙/隔离 | 允许、拒绝、会话起止（写卡时核对） | `src_ip`、`src_port`、`dst_ip`、`dst_port`、`protocol`、`policy_id`、`action`、`direction`、`dst_zone` | 分段边界与异常出向观测；只输出占位符化的地址 |
| VPN / 堡垒机 | 登录、会话、命令审计（写卡时核对） | `user_id`、`role`、`session_id`、`client_ip`、`mfa_result`、`command_hash`、`ticket_id` | 运维特权访问与 MFA 核对；不保存命令中的凭据 |
| HSM / 密钥管理 | 密钥操作与角色认证（写卡时核对） | `partition_id`、`key_handle`、`operation`、`mechanism`、`user_id`、`result_code`、`ticket_id`、`tamper_event` | 与 [HSM与PCI-DSS4.0检查卡](../检查卡/HSM与PCI-DSS4.0.md) 联合核对 |
| 支付应用 / 数据库 | 交易与数据访问审计（写卡时核对） | `pan_token`、`cardholder_data_class`、`query_type`、`affected_rows`、`operator_id`、`result_code` | PAN 掩码与批量访问观测；禁止明文 PAN/PIN/Track2 |
| 集中与响应 | 告警与事件响应记录 | `alert_id`、`cde_segment_id`、`incident_response_ticket_id`、`acquirer_notified`、`notification_time` | 衔接 PCI-DSS 12.10 支付卡数据事件响应与通报流程 |

## 规则方向与误报对照

- 规则方向：
  1. CDE 边界异常出向：目的区不在批准清单的 `ALLOW` 流量、边界拒绝后同来源短时反复尝试、非运维窗口的 CDE 入向管理连接。
  2. 数据与密钥合规：明文 PAN 或超掩码位数出现在日志、敏感 HSM 操作无 `<TICKET_ID>` 或单角色完成双控操作。
  3. 身份与运维：VPN/MFA 连续失败后成功、堡垒机会话绕过、共享账号在 CDE 内执行特权操作。
  4. 日志与分段完整性：某 CDE 资产日志断流、时间同步漂移、分段策略变更无变更工单、12 个月留存不足。
- 误报与调优：支付网关与收单机构白名单出向、批量清算、计划密钥轮换、漏洞扫描与灾备演练均会产生高音量边界与密钥事件；按批准数据流图、资产标签与 `<TICKET_ID>` 建白名单并分级；长数字正则可能误命中订单号，须结合字段名二次确认；12.10 通报触发与告警分级须与支付品牌/收单机构流程对齐，具体时限按现行标准与合同核对。本卡未在真实 CDE 运行，规则未实测，证据状态为 `文档核对`。

## 来源与许可

- 来源：PCI Security Standards Council《PCI DSS v4.0.1》要求 1（网络分段）、要求 3（PAN 保护）、要求 6、要求 10（日志与监控）、要求 11（安全测试）、要求 12.10（事件响应与通报）；库内 [HSM与PCI-DSS4.0检查卡](../检查卡/HSM与PCI-DSS4.0.md)；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-111`。
- 版本与取得时间：PCI-DSS v4.0.1 通用口径，未取得现场 CDE 拓扑、设备日志字典与真实日志；取得时间 2026-12-24。
- 许可：PCI DSS 归 PCI SSC 所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 CDE 的只读日志映射与规则初筛；不查询真实 PAN、不修改分段或阻断策略；具体事件号与子项以现行标准和现场字典核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。字段映射与规则脚本依据公开标准静态核对，未在真实 CDE/支付环境运行；`<EVENT_ID>` 与厂商字段名须写卡时核对。
