# EOL 资产隔离与补偿控制检查卡（B-DEEP-115）

适用系统与版本：停止支持（EOL/EOS）或长期未修补的操作系统、中间件与网络设备（Linux/Windows 发行版、老旧应用与固件，版本按现场资产清单核对）；补偿控制含微隔离、跳转机、强制 MFA、虚拟补丁/IDS 规则、只读镜像与备份恢复、例外审批与复核周期 ｜ 权限与前提：只读核对资产版本、隔离与防火墙策略、跳转机/MFA 配置、备份与恢复演练记录；不安装补丁、不变更微隔离/IDS 策略、不重启服务、不对 EOL 资产做主动漏洞利用或扫描 ｜ 完整命令：见 `## 完整命令`（Linux `/etc/os-release`/`uname`/包清单、Windows `Get-CimInstance Win32_OperatingSystem`/`Get-NetFirewallRule`、离线 Python 风险分级与例外到期核查） ｜ 预期输出或字段样例：EOL 资产清单与风险等级、微隔离策略与跳转机/MFA 覆盖状态、IDS/虚拟补丁规则版本、黄金镜像哈希、备份成功率与最近恢复演练日期、例外 `<EXCEPTION_ID>` 到期与复核状态 ｜ 失败或空结果判据：仅凭版本号不能判断是否已由厂商扩展支持或已装热补丁，须核对支持生命周期与补丁台账；无 `<EXCEPTION_ID>` 与复核日期属于例外治理缺口；备份作业显示成功但未做恢复演练不等于可恢复 ｜ 对应事件与日志字段：资产版本与 EOL 日期、微隔离拒绝/放行、跳转机登录与 MFA 结果、IDS/虚拟补丁告警、备份与恢复演练、例外审批与复核；`<LOG_PATH>`、`<EVENT_ID>`、`<ASSET_ID>`、`<EXCEPTION_ID>`（厂商事件号写卡时核对） ｜ 来源与许可：NIST SP 800-40（补丁与虚拟补丁）、NIST SP 800-207（零信任微隔离思路）、CIS Controls v8 资产与漏洞管理、库内 [补偿控制有效性检测映射](../检测映射/补偿控制有效性.md)；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-115`，新增条目，衔接 `B-IDN-12` 遗留认证例外；补偿控制有效性的规则方向与误报边界见 [补偿控制有效性](../检测映射/补偿控制有效性.md)。本卡不提供针对真实第三方 EOL 产品的攻击步骤，仅做只读隔离与补偿控制核对。

## 适用系统与版本

- EOL/未修补资产清单与风险分级：字段含 `<ASSET_ID>`、`os_or_product`、`version`、`eol_date`、`supported_until`（含扩展支持）、`patch_level`、`exposure`（互联网/内网/隔离）、`asset_criticality`、` exploited_in_wild`（是否有公开在野利用）、`compensating_controls`、`risk_tier`（高/中/低）、`<EXCEPTION_ID>`、`review_cycle_days`。风险分级由暴露面、严重性、资产重要性与补偿控制有效性共同决定，不单凭 CVSS 分值。
- 补偿控制核对项：
  - 微隔离：东西向允许列表、默认拒绝、管理端口仅来自跳转机；变更须有工单。
  - 跳转机与强制 MFA：所有管理会话经跳转机且通过 MFA；无绕过直连路径（结合网络策略与登录日志交叉核对）。
  - 虚拟补丁与 IDS 规则：规则包版本、启用状态、覆盖漏洞编号与误报调优记录；只做规则元数据核对，不在此执行攻击验证。
  - 只读镜像与备份恢复：黄金镜像只读标记与哈希、快照/备份周期、最近恢复演练日期、RTO/RPO 达成记录。
  - 例外审批与复核：`<EXCEPTION_ID>`、批准人、到期日、复核周期（如高危季度/月度，按组织制度核对）、到期自动提醒或失效策略。
- 占位符：`<LOG_PATH>`、`<EVID_DIR>`、`<OUT>`、`<ASSET_ID>`、`<EXCEPTION_ID>`、`<RULE_PATH>`、`<IMAGE_BASELINE>`、`<TICKET_ID>`、`<HOSTNAME>`、`<EVENT_ID>`、`<USER_ID>`、`<TARGET_IP>`。

## 权限与前提

- 只读边界：只读版本、策略导出、规则清单、备份与演练台账；不执行漏洞利用、不修改防火墙/IDS/备份策略、不触发备份或恢复演练、不更改资产配置。
- 授权与证据：EOL 资产常处于隔离补偿环境，核对所需导出由授权运维提供；不外传真实资产 IP、账号与漏洞细节，报告用 `<ASSET_ID>` 占位。
- 前提：取得资产与生命周期清单、批准基线 `<RULE_PATH>`/`<IMAGE_BASELINE>`、例外审批台账、跳转机与 MFA 配置、备份与恢复演练记录。

## 完整命令

```bash
# 1) Linux 只读版本与包清单（输出到受控 <EVID_DIR>，不执行升级或漏洞扫描）
cat /etc/os-release 2>/dev/null | grep -E '^(NAME|VERSION_ID|PRETTY_NAME)='
uname -a
{ dpkg-query -W -f='${binary:Package}\t${Version}\n' 2>/dev/null ||
  rpm -qa --qf '%{NAME}\t%{VERSION}-%{RELEASE}\n' 2>/dev/null; } | head -n 80 > <EVID_DIR>/pkg_inventory.txt
iptables -S 2>/dev/null | head -n 60 > <EVID_DIR>/iptables.txt
```

参数就地说明：`/etc/os-release` 与 `uname -a` 核对发行版与内核版本；`dpkg-query`/`rpm -qa` 只读列包版本供与批准补丁基线比对；`iptables -S` 只读导出规则（`nft list ruleset` 用于 nftables 环境，按现场核对）；版本号仅用于登记 EOL 与补丁差距，不推断已安装热补丁。

```powershell
# 2) Windows 只读版本、防火墙策略与关键组件版本
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, OSArchitecture, InstallDate
Get-NetFirewallRule -ErrorAction SilentlyContinue | Where-Object { $_.Enabled -eq 'True' } |
  Select-Object Name, DisplayName, Direction, Action, Profile |
  Export-Csv -Path <EVID_DIR>/fw_rules.csv -NoTypeInformation -Encoding UTF8
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -ErrorAction SilentlyContinue |
  Select-Object Release, Version
```

参数就地说明：`Get-CimInstance Win32_OperatingSystem` 读取系统版本与构建号（对照厂商支持生命周期）；`Get-NetFirewallRule` 只读导出启用规则以核对默认拒绝与来源限制；`Get-ItemProperty` 读取 .NET Framework 版本；旧版 Windows 无 `Get-NetFirewallRule` 时改用 `netsh advfirewall firewall show rule name=all` 只读导出。

```bash
# 3) 离线风险分级与例外到期核查（输入为脱敏资产台账 JSON 与当前日期）
python3 - <ASSET_JSON> <TODAY_YYYYMMDD> <OUT> <<'PY'
import datetime, json, sys

path, today_s, out_path = sys.argv[1:4]
today = datetime.date.fromisoformat(today_s)
assets = json.load(open(path, encoding='utf-8'))
records, findings = [], []
for a in assets:
    eol = a.get('eol_date')
    eol_passed = False
    if eol:
        try:
            eol_passed = datetime.date.fromisoformat(eol) < today
        except ValueError:
            pass
    ctrls = a.get('compensating_controls') or {}
    coverage = sum(bool(ctrls.get(k)) for k in ('microsegmentation', 'jump_host', 'mfa', 'virtual_patch_or_ids', 'readonly_image', 'tested_backup'))
    exposure = a.get('exposure', 'internal')
    criticality = a.get('asset_criticality', 'medium')
    exploited = bool(a.get('exploited_in_wild'))
    if eol_passed or not a.get('patch_current'):
        score = (3 if exposure == 'internet' else 1) + (2 if criticality == 'high' else 1) + (2 if exploited else 0) + (6 - coverage)
        tier = 'high' if score >= 9 else ('medium' if score >= 6 else 'low')
    else:
        score, tier = 0, 'supported'
    exp = a.get('exception') or {}
    exp_date = exp.get('expire_date')
    expired = False
    if exp_date:
        try:
            expired = datetime.date.fromisoformat(exp_date) < today
        except ValueError:
            pass
    if eol_passed and (tier == 'high' or not exp.get('id')):
        findings.append({'asset_id': a.get('asset_id'), 'rule': 'eol_without_approved_exception' if not exp.get('id') else 'high_risk_eol', 'tier': tier})
    if expired:
        findings.append({'asset_id': a.get('asset_id'), 'rule': 'exception_expired', 'expire_date': exp_date})
    if eol_passed and coverage < 3:
        findings.append({'asset_id': a.get('asset_id'), 'rule': 'insufficient_compensating_controls', 'coverage': coverage})
    records.append({'asset_id': a.get('asset_id'), 'tier': tier, 'score': score, 'coverage': coverage, 'exception_expired': expired})
result = {'assets': len(records), 'tier_counts': {t: sum(1 for r in records if r['tier'] == t) for t in ('high','medium','low','supported')}, 'findings': findings}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
print(json.dumps(result, ensure_ascii=False))
PY
```

参数就地说明：`coverage` 统计六类补偿控制的登记覆盖数（仅代表台账登记，不等于运行有效性）；`score` 为暴露面（互联网 3/内网 1）+ 重要性（高 2/其他 1）+ 在野利用（2）+ 补偿缺口（6-覆盖数）的自写初筛公式，阈值按组织风险模型调整；`exception_expired` 按到期日检查复核状态；输出只含 `<ASSET_ID>`，不含真实资产地址或漏洞细节。

## 预期输出或字段样例

资产台账合成样例：

```json
{"asset_id": "<ASSET_ID>", "os_or_product": "<PRODUCT>", "version": "<VERSION>", "eol_date": "2024-12-31", "patch_current": false, "exposure": "internal", "asset_criticality": "high", "exploited_in_wild": true, "compensating_controls": {"microsegmentation": true, "jump_host": true, "mfa": true, "virtual_patch_or_ids": false, "readonly_image": true, "tested_backup": false}, "exception": {"id": "<EXCEPTION_ID>", "expire_date": "2026-11-30", "review_cycle_days": 90}}
```

离线核对合成输出：

```json
{"assets": 42, "tier_counts": {"high": 6, "medium": 11, "low": 3, "supported": 22}, "findings": [{"asset_id": "<ASSET_ID>", "rule": "exception_expired", "expire_date": "2026-11-30"}, {"asset_id": "<ASSET_ID>", "rule": "insufficient_compensating_controls", "coverage": 4}]}
```

## 失败或空结果判据

- 版本命令返回空或权限不足：结论写「未核实（权限/采集缺口）」，由授权运维导出版本清单，不把「查不到」写成「已打补丁」。
- 版本号已过 EOL 但存在扩展支持或热补丁：须核对厂商支持合同与补丁台账后再分级，不能只凭发行版 EOL 日期定高危。
- 补偿控制字段齐全但无运行证据：台账覆盖不等于有效，须结合 [补偿控制有效性](../检测映射/补偿控制有效性.md) 的拒绝日志、MFA 结果与 IDS 告警交叉验证。
- 备份状态成功但无恢复演练记录：标「可恢复性未验证」，不得判定备份满足恢复要求。
- 例外无到期日或已过期：记为例外治理缺口；高危 EOL 资产在补偿控制不足时应上调风险等级并推动迁移或隔离。

## 对应事件与日志字段

| 来源 | `<EVENT_ID>` / 类型 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| 资产与生命周期 | 资产登记与 EOL 台账 | `<ASSET_ID>`、`os_or_product`、`version`、`eol_date`、`supported_until`、`patch_level`、`exposure`、`asset_criticality` | 风险分级输入；与厂商支持生命周期核对 |
| 微隔离与跳转机 | 拒绝/放行、跳转机会话与 MFA（写卡时核对） | `src_ip`、`dst_ip`、`policy_id`、`action`、`session_id`、`<USER_ID>`、`mfa_result`、`client_ip` | 验证隔离与强制 MFA 实际覆盖；与策略基线比对 |
| 虚拟补丁与 IDS | 规则包版本与告警（写卡时核对） | `rule_pack_version`、`rule_id`、`cve_ref`、`enabled`、`alert_count`、`last_update` | 规则启用与时效性核对；不执行攻击验证 |
| 镜像与备份恢复 | 黄金镜像哈希、备份作业与演练记录 | `<IMAGE_BASELINE>`、`image_hash`、`backup_job_id`、`backup_status`、`restore_drill_date`、`rto_actual`、`rpo_actual` | 只读镜像与可恢复性核对；成功备份不等于可恢复 |
| 例外与复核 | 审批与到期复核 | `<EXCEPTION_ID>`、`approver_id`、`expire_date`、`review_cycle_days`、`last_review_date`、`compensating_controls` | 衔接 `B-IDN-12` 遗留认证例外治理 |

## 来源与许可

- 来源：NIST SP 800-40 Rev. 4《Guide to Enterprise Patch Management Planning》（虚拟补丁与补偿控制思路）；NIST SP 800-207《Zero Trust Architecture》（微隔离与持续验证思路）；CIS Controls v8 控制 1（资产清单）与控制 7（漏洞管理）；库内 [补偿控制有效性检测映射](../检测映射/补偿控制有效性.md)；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-115`。
- 版本与取得时间：按上述公开框架通用口径核对，未取得现场资产台账与厂商支持合同；取得时间 2026-12-24。
- 许可：NIST 与 CIS 文档归各自发布方所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 EOL/未修补资产的只读隔离与补偿控制核对；不执行漏洞利用、不修改策略或备份；风险分级公式需按组织制度校准。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。命令、字段与分级公式依据公开框架静态核对，未在真实 EOL 资产或隔离环境运行；`<EVENT_ID>` 与厂商支持状态须写卡时核对。
