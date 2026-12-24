# HSM 与 PCI-DSS 4.0 检查卡（B-DEEP-111）

适用系统与版本：硬件安全模块 HSM（PKCS#11、FIPS 140-2/3 Level 3，按模块认证范围核对）与 PCI-DSS v4.0/v4.0.1 要求 3/6/10/11/12.10 ｜ 权限与前提：只读核对 PKCS#11 插槽与公开对象属性、HSM 审计日志与台账；不导出私钥、不执行密钥生成/注入/销毁、不修改分区与角色策略、不接触真实 PAN/PIN；仅自有或书面授权模块 ｜ 完整命令：见 `## 完整命令`（`pkcs11-tool -L`/`--list-objects --type pubkey,cert`、只读日志导出、离线 Python 密钥访问与 PAN 掩码/留存核对） ｜ 预期输出或字段样例：插槽 `label`/`manufacturerID`/`model`/`firmwareVersion` 与 `CKF_*` 标志、公开对象 `CKA_EXTRACTABLE=false` 登记、密钥访问日志 `key_handle`/`partition_id`/`operation`/`user_id`/`role`/`result_code`、PAN 掩码与 12 个月留存跨度 ｜ 失败或空结果判据：`pkcs11-tool -L` 无输出属于驱动/接入缺口；公开对象属性不能单独证明私钥不可导出，须结合模块认证与固件 attestation；无密钥仪式与双人审批台账时不能判双控有效；PCI-DSS 子项与通报时限以现行标准原文核对 ｜ 对应事件与日志字段：PKCS#11 `CK_TOKEN_INFO` 与对象属性、HSM 审计事件操作类型与返回码、CDE 支付应用日志；`<LOG_PATH>`、`<EVENT_ID>`（厂商事件号写卡时核对）、`<KEY_HANDLE>`、`<PAN_TOKEN>` ｜ 来源与许可：PCI-DSS v4.0.1 要求 3/6/10/11/12.10、PKCS#11 标准、FIPS 140-2/3 公开口径、库内 [HSM与外设管控基线](../../../二进制/固件与硬件安全/检查卡/HSM与外设管控基线.md)；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-111`，细化 `B-CRY-07` 并衔接 AWS PCI-DSS 12.10 通报条目；CDE 日志字段与告警方向见 [CDE日志映射](../检测映射/CDE日志映射.md)。FIPS 认证范围、PCI-DSS 子项编号与 HSM 厂商事件号以现行标准与模块证书核对。

## 适用系统与版本

- HSM 与 PKCS#11：`CK_TOKEN_INFO` 常见可读字段 `label`、`manufacturerID`、`model`、`serialNumber`（登记哈希而非明文）、`flags`（如 `CKF_TOKEN_INITIALIZED`、`CKF_LOGIN_REQUIRED`）、`ulMaxSessionCount`、`firmwareVersion`；公开对象属性 `CKA_CLASS`、`CKA_LABEL`、`CKA_KEY_TYPE`、`CKA_EXTRACTABLE`、`CKA_PRIVATE`。`CKA_EXTRACTABLE=false` 只反映对象属性，不可单独证明密钥永不离开模块。
- FIPS 140-2/3 Level 3：模块级物理防拆与篡改响应、基于角色的身份鉴别、密钥明文不以可读形式离开模块边界（认证范围以 CMVP 证书与安全策略为准）；Level 3 不等于所有上层密钥仪式自动合规。
- 密钥分区与双控仪式：分区/角色分离（如安全官、操作员、审计员）、M-of-N 或双人双控的密钥生成/注入/备份/恢复/销毁记录；每次仪式须有 `<TICKET_ID>`、参与者、时间窗、模块序列号哈希、固件版本与审计日志引用。
- PCI-DSS v4.0.1 索引：要求 3（PAN 存储保护与展示掩码，常见最多前 6 后 4）、要求 6（安全开发与漏洞修补）、要求 10（审计日志条目、日志保护与留存，v4.0 要求审计日志历史至少 12 个月且最近 3 个月可立即分析，具体子项写卡时核对）、要求 11（漏洞扫描、入侵检测与文件完整性）、要求 12.10（支付卡数据事件响应与通报，含与收单机构/卡组织联络流程，具体子项核对原文）。
- 占位符：`<LOG_PATH>`、`<EVID_DIR>`、`<OUT>`、`<KEY_HANDLE>`、`<PAN_TOKEN>`、`<PARTITION_ID>`、`<USER_ID>`、`<TICKET_ID>`、`<HOSTNAME>`、`<MODULE_JSON>`、`<EVENT_ID>`、`<LOG_TTL_MONTHS>`。

## 权限与前提

- 只读边界：只列插槽与公开对象、只读取脱敏审计日志与合规台账；不执行 `pkcs11-tool --write-object`/密钥导入导出/密钥生成，不登录特权角色、不修改分区或 HSM 策略。
- 数据边界：禁止在日志与报告中保存 PAN 明文、PIN、Track2、CVV 或私钥；发现明文 PAN 记为要求 3/10 合规缺陷，只保留命中字段名与条数。
- 前提：取得模块认证证书与安全策略、`<MODULE_JSON>` 台账、密钥仪式与变更工单、CDE 边界图与日志留存策略。

## 完整命令

```bash
# 1) PKCS#11 只读列插槽与公开对象（不访问私钥对象）
pkcs11-tool -L 2>/dev/null
pkcs11-tool --list-objects --type pubkey,cert 2>/dev/null | head -n 60

# 2) 只读抽取 HSM/客户端日志中的密钥操作与认证结果（按厂商日志路径替换）
rg -n -i 'key|partition|login|auth|tamper|decrypt|sign|unwrap|denied' <LOG_PATH> 2>/dev/null | head -n 60 > <EVID_DIR>/hsm_extract.txt
```

参数就地说明：`-L` 列可用插槽与令牌信息；`--list-objects --type pubkey,cert` 只查询公钥与证书，不触碰私钥；`rg -n -i` 只做只读文本筛选，正式分析须先脱敏；字段与输出格式随 `pkcs11-tool` 版本与厂商模块变化。

```bash
# 3) 离线合规核对：PAN 掩码、密钥访问日志与 12 个月留存（输入均为合成/脱敏 JSONL）
python3 - <LOG_PATH> <MODULE_JSON> <LOG_TTL_MONTHS> <OUT> <<'PY'
import calendar, json, re, sys
from datetime import datetime, timezone

path, module_path, months, out_path = sys.argv[1:5]
months = int(months)
module = json.load(open(module_path, encoding='utf-8'))
findings, times, operations = [], [], {}
pan_mask = re.compile(r'\b\d{6}\*{2,}\d{4}\b')
pan_plain = re.compile(r'\b\d{13,19}\b')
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
        op = r.get('operation')
        if op:
            operations[op] = operations.get(op, 0) + 1
        text = json.dumps(r, ensure_ascii=False)
        if pan_plain.search(re.sub(r'\b\d{6}\*{2,}\d{4}\b', '', text)):
            findings.append({'rule': 'possible_plaintext_pan', 'field_sample': '<REDACTED>'})
        elif pan_mask.search(text):
            pass  # 合规掩码，仅计数不回显
        if r.get('result_code') not in ('0', 'OK', None):
            findings.append({'rule': 'hsm_operation_failed', 'operation': op, 'result_code': r.get('result_code')})
for key in ('fips_cert_scope', 'partition_id', 'key_ceremony_ticket_id', 'dual_control', 'audit_log_retention_months'):
    if not module.get(key):
        findings.append({'rule': 'module_compliance_field_missing', 'field': key})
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
result = {'findings': findings, 'finding_count': len(findings), 'operations': operations, 'retention': retention}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
print(json.dumps({'finding_count': len(findings), 'operations': len(operations)}, ensure_ascii=False))
PY
```

参数就地说明：`pan_mask` 匹配 6 位前缀 + 掩码 + 4 位后缀的合规展示形式；`pan_plain` 在剔除合规掩码后再匹配 13–19 位连续数字，命中只记规则名不回显内容；`module` 台账字段缺失记为合规登记缺口；`months` 按 PCI-DSS 要求 10 的 12 个月口径（自然月）核对；脚本只针对脱敏输入，不在生产原始日志上直接运行。

## 预期输出或字段样例

PKCS#11 插槽合成样例：

```text
Slot 0: <MANUFACTURER_ID> <MODEL> (<TOKEN_LABEL>)
  token state: initialized, login required, firmware <FW_VERSION>
  max sessions: <N>
```

HSM 密钥访问日志脱敏合成样例：

```json
{"time": "2026-12-24T02:15:03Z", "module_id_hash": "<HASH>", "partition_id": "<PARTITION_ID>", "key_handle": "<KEY_HANDLE>", "operation": "decrypt", "mechanism": "RSA_PKCS_OAEP", "user_id": "<USER_ID>", "role": "operator", "client_ip": "<HOSTNAME>", "result_code": "0", "ticket_id": "<TICKET_ID>"}
```

离线核对合成输出：

```json
{"findings": [{"rule": "module_compliance_field_missing", "field": "dual_control"}], "finding_count": 1, "operations": {"decrypt": 8421, "sign": 3102}, "retention": {"earliest_utc": "2025-12-20T00:00:00+00:00", "latest_utc": "2026-12-24T00:00:00+00:00", "required_cutoff_utc": "2025-12-24T00:00:00+00:00", "covers_required_months": true}}
```

## 失败或空结果判据

- `pkcs11-tool -L` 无输出或报找不到模块：驱动/模块路径或设备接入问题，属采集缺口，不是「无密钥」。
- `--list-objects` 只见公钥/证书：符合只读边界；私钥不可导出需以模块认证、固件 attestation 与密钥仪式台账联合证明，不能仅凭 `CKA_EXTRACTABLE=false`。
- 密钥访问日志空输出或留存 <12 个月：核对 HSM 审计导出、集中日志生命周期与最近 3 个月可立即分析能力；结论写「留存不足」而非「无异常操作」。
- `possible_plaintext_pan` 命中：按 PCI-DSS 要求 3/10 登记合规缺陷，不在报告复制原始卡号；先确认是否为测试卡号或掩码规则差异。
- 模块认证范围缺失或过期：FIPS 证书与安全策略须核对证书编号、算法与固件版本；过期或与固件不匹配时标「认证范围待核实」。

## 对应事件与日志字段

| 来源 | 事件/类型标识 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| PKCS#11 | `C_GetTokenInfo`、`C_GetAttributeValue`（公开对象） | `label`、`manufacturerID`、`model`、`firmwareVersion`、`flags`、`CKA_KEY_TYPE`、`CKA_EXTRACTABLE`、`CKA_PRIVATE` | 模块身份与公开对象属性核对；不证明私钥永不出模块 |
| HSM 审计日志 | 密钥操作与角色认证事件（`<EVENT_ID>` 写卡时核对） | `partition_id`、`key_handle`、`operation`、`mechanism`、`user_id`、`role`、`session_id`、`client_ip`、`result_code`、`tamper_event` | 异常密钥使用、双控绕过与防拆事件；字段按厂商文档核对 |
| 密钥仪式台账 | 生成/注入/备份/恢复/销毁仪式 | `<TICKET_ID>`、`participants`、`m_of_n`、`module_id_hash`、`firmware_version`、`ceremony_hash`、`dual_control` | 双人控制与分区管理合规登记 |
| PCI-DSS 审计 | 要求 3/6/10/11/12.10 自查项 | `pan_mask_rule`、`log_retention_months`、`immediate_analysis_months`、`cde_segment_id`、`incident_response_ticket_id` | 与 CDE 日志映射和 12.10 通报条目衔接；子项以标准原文核对 |

## 规则方向与误报对照

- 规则方向：
  1. 密钥操作越界：非维护窗口、非批准角色或缺少 `<TICKET_ID>` 的 `unwrap`/`import`/密钥删除操作；分区间异常访问。
  2. 认证与防拆：HSM 角色认证连续失败后成功、`tamper_event` 非零、固件版本偏离认证证书范围。
  3. PAN 与敏感数据合规：日志/导出出现明文 PAN 或超过允许掩码位数，或 PIN/Track2/CVV 出现在日志中。
  4. 日志与留存退化：HSM 审计被关闭、导出中断、12 个月留存或最近 3 个月即时分析不满足要求。
- 误报与调优：支付峰值与批量结算会放大 `decrypt`/`sign` 计数，按业务时段与交易量基线分级；计划密钥轮换与灾备切换会产生集中密钥操作，须关联 `<TICKET_ID>` 与双人仪式记录；不同厂商的对象属性与事件号不可直接复用；`pan_plain` 正则可能误命中长数字订单号，须结合字段名与卡号 Luhn 校验二次确认。本卡未连接真实 HSM，规则未实测，证据状态为 `文档核对`。

## 来源与许可

- 来源：PCI Security Standards Council《PCI DSS v4.0.1》要求 3/6/10/11/12.10；PKCS#11 标准与 `pkcs11-tool` 文档；FIPS 140-2/3（CMVP 公开认证口径）；库内 [HSM与外设管控基线](../../../二进制/固件与硬件安全/检查卡/HSM与外设管控基线.md)；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-111`。
- 版本与取得时间：PCI-DSS v4.0.1 与上述标准/工具通用口径，未取得现场模块证书、厂商手册与真实审计日志；取得时间 2026-12-24。
- 许可：PCI DSS、PKCS#11、FIPS 与工具文档归各自发布方所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 HSM 与 CDE 环境的只读核对；不导出私钥、不接触真实 PAN/PIN、不修改模块配置或密钥；子项编号、字段与留存口径以现行标准与厂商文档核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。命令与字段依据公开标准与库内基线静态核对，未在真实 HSM 或 CDE 环境运行；`<EVENT_ID>` 与 PCI-DSS 子项须写卡时核对。
