# 旧 Unix 与旧 Windows 审计基线（B-DEEP-109）

适用系统与版本：AIX（`audit`、`/etc/security/audit/config`、`binaudit`/`auditpr`）、Solaris（BSM/`auditd`、`/etc/security/audit_control`、`praudit`/`auditreduce`）、HP-UX Auditing（`audsys`/`audisp`，命令按版本核对）、旧版 Windows 2000/XP/Server 2003 安全日志（如 **624**、**692**，具体含义按版本事件描述核对）与 WEF/syslog 集中；基线项 `.rhosts`/`/etc/hosts.equiv`、SMBv1、NTLMv1 ｜ 权限与前提：只读读取审计配置、审计 trail 与注册表/服务配置；不启停审计服务、不修改审计配置、不清理事件日志、不启用 rlogin/rsh、不降低 SMB/NTLM 安全级别；旧系统通常在隔离补偿环境核对 ｜ 完整命令：见 `## 完整命令`（`audit query`、`praudit`/`auditreduce`、`binaudit`/`auditpr`、`reg query`、`wevtutil qe`/`eventquery.vbs`、离线 Python `.rhosts` 与注册表基线核对） ｜ 预期输出或字段样例：审计服务开关与事件类、BSM token `auid`/`euid`/`argv`/`return`、旧版 Windows 事件号与字段、`.rhosts` 命中清单、`LmCompatibilityLevel` 与 SMBv1 状态 ｜ 失败或空结果判据：审计 trail 为二进制或已被轮转覆盖时解析失败不等于「无事件」；Windows 2000/2003 不支持原生 WEF（Vista/2008 起引入），无 WEF 订阅属平台限制；692 等旧事件号含义随 Service Pack/语言包变化，写卡时核对事件描述 ｜ 对应事件与日志字段：AIX audit events（如 `AUTH_login`/`AUTH_checkpass`/`FILE_open`，按 `/etc/security/audit/events` 核对）、Solaris BSM `lo_login`/`execve`/`open` 等、Windows **624**（用户账户创建）、**692**（旧版 Windows 事件号，含义写卡时核对）、现代对应 **4720** 等；`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>` ｜ 来源与许可：IBM AIX Security Guide、Oracle Solaris Auditing 文档、HP-UX Auditing 文档、Microsoft 旧版 Windows 安全事件与 `LmCompatibilityLevel` 文档；项目补写 MIT，取得 2026-12-24 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-109`，关联 `B-POST-06`、`B-AUDIT-20`。旧 Unix 与旧 Windows 的审计开关、事件号映射与工具语法按具体版本和补丁级别核对；本卡写「有把握的通用口径 + 写卡时核对」两部分，不把现代审计命令套到不支持的系统上。

## 适用系统与版本

- AIX：`audit` 子系统配置文件 `/etc/security/audit/config`（`start`/`stop`、`classes`、`objects`）、事件定义 `/etc/security/audit/events`、二进制 trail（`binaudit`/`auditpr` 解析）；登录类事件名如 `AUTH_login`、`AUTH_checkpass`，文件访问如 `FILE_open`（具体名称按现场 `events` 文件核对）。
- Solaris：BSM 审计，`/etc/security/audit_control` 中的 `dir`、`flags`、`naflags`、`minfree`，审计文件或目录 `/var/audit/*`，`praudit`（可读输出）、`auditreduce`（按时间/用户/事件筛选）；BSM token 含 `header`、时间戳、`auid`、`euid`、`pid`、`argv`、`return`、`error`；事件名如 `lo_login`、`su`、`execve`、`open`（按版本手册核对）。
- HP-UX Auditing：`/etc/rc.config.d/auditing` 与 `audsys`/`audisp`/`audprc` 一类工具（具体命令与参数写卡时核对 HP-UX 版本手册）；日志目录占位 `<LOG_PATH>`。
- 旧版 Windows：Windows 2000/XP/Server 2003 安全日志中的账户管理事件 **624**（用户账户创建）等旧事件号；**692** 按任务清单列出，但含义须按现场 Windows 版本事件描述核对，不与现代事件号混用；现代 Windows Vista/2008 起对应 **4720**（创建用户）、**4732**（本地安全组添加成员）、**4624/4625**（登录）等，映射表写卡时核对。Windows 2000/2003 无原生 Windows Event Forwarding（WEF 从 Vista/2008 引入），集中化通常依赖第三方 syslog 代理或集中采集器。
- 基线风险项：`.rhosts`、`/etc/hosts.equiv` 与 `rlogin`/`rsh`/`rexec`（信任关系滥用）；SMBv1（如 Windows 8.1/Server 2012 R2 及更早版本通过 `HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters` 的 `SMB1` 值或角色功能禁用，具体按版本核对）；NTLMv1 通过 `HKLM\SYSTEM\CurrentControlSet\Control\Lsa` 的 `LmCompatibilityLevel`（常用目标值 `5` = 仅发送 NTLMv2 响应并拒绝 LM/NTLM，按策略核对）。
- 占位符：`<LOG_PATH>`、`<AUDIT_TRAIL>`、`<EVID_DIR>`、`<EVENT_ID>`、`<HOSTNAME>`、`<USER_ID>`、`<RULE_PATH>`、`<OUT>`。

## 权限与前提

- 只读边界：仅读取配置、审计 trail 副本与注册表；不执行 `audit start/stop/on/off`、`auditconfig`、`audsys -e/-d`、`net stop`/`net start`、注册表写入或 `wevtutil cl`；对旧系统历史日志只做离线副本分析。
- 隔离要求：旧 Unix/Windows 常为 EOL 系统，核对应在隔离补偿环境中进行，遵循最小权限与只读快照，避免影响生产业务。
- 前提：取得系统版本与补丁级别、审计配置副本、事件号对照表、集中采集拓扑与批准基线 `<RULE_PATH>`。

## 完整命令

```bash
# 1) AIX：只读查看审计状态与配置
audit query 2>/dev/null
grep -E '^\s*(start|stop|classes|users|objects)' /etc/security/audit/config 2>/dev/null
# 二进制 trail 解析为可读文本（输入为授权的 trail 副本，不改动原文件）
binaudit -d <AUDIT_TRAIL> 2>/dev/null | auditpr -h 2>/dev/null | head -n 60 > <EVID_DIR>/aix_audit.txt

# 2) Solaris：只读查看审计控制与 BSM 记录
grep -E '^\s*(dir|flags|naflags|minfree|plugin)' /etc/security/audit_control 2>/dev/null
auditreduce -a <START_TIME> -b <END_TIME> -u <USER_ID> <LOG_PATH> 2>/dev/null | praudit 2>/dev/null | head -n 60 > <EVID_DIR>/bsm_audit.txt
```

参数就地说明：`audit query` 显示 AIX 审计是否运行；`binaudit -d`/`auditpr -h` 解析二进制 trail 与头字段（具体选项按 AIX 版本手册核对）；`/etc/security/audit_control` 的 `flags`/`naflags` 决定记录哪些事件类；`auditreduce -a/-b/-u` 按时间起止与用户筛选 BSM 记录，`praudit` 转为可读 token 行。

```powershell
# 3) 旧版 Windows：注册表只读基线（SMBv1 / NTLM）与事件日志查询
reg query "HKLM\SYSTEM\CurrentControlSet\Control\Lsa" /v LmCompatibilityLevel
reg query "HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters" /v SMB1
# Vista/2008 及以后可用 wevtutil qe；Windows 2000/2003 常用 eventquery.vbs（按现场是否提供核对）
wevtutil qe Security /q:"*[System[(EventID=624 or EventID=692)]]" /f:text /c:20 /rd:true
```

参数就地说明：`reg query` 只读显示键值；`LmCompatibilityLevel=5` 表示拒绝 LM 与 NTLMv1（按现行策略核对）；`SMB1=0` 表示禁用 SMBv1 服务端（生效条件与版本核对）；`wevtutil qe Security /q:... /f:text /c:20 /rd:true` 按事件 ID 取最新 20 条文本，旧版无 `wevtutil` 时改用 `eventquery.vbs` 或离线解析导出的 `.evt` 文件。

```bash
# 4) 离线基线核对：.rhosts/hosts.equiv 信任项与注册表导出摘要
python3 - <TRUST_FILE> <EVID_DIR>/legacy_baseline.json <OUT> <<'PY'
import json, re, sys

trust_path, reg_path, out_path = sys.argv[1:4]
findings = []
with open(trust_path, encoding='utf-8', errors='replace') as fh:
    for lineno, line in enumerate(fh, 1):
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        # 允许只保存哈希与行号，不回显真实主机名/用户
        findings.append({'rule': 'rhosts_trust_entry', 'line': lineno, 'entry_hash': __import__('hashlib').sha256(s.encode()).hexdigest()[:12]})
reg_text = open(reg_path, encoding='utf-8', errors='replace').read()
m = re.search(r'LmCompatibilityLevel\s+REG_DWORD\s+0x([0-9a-fA-F]+)', reg_text)
lm = int(m.group(1), 16) if m else None
if lm is None or lm < 5:
    findings.append({'rule': 'ntlmv1_not_restricted', 'LmCompatibilityLevel': lm})
if re.search(r'SMB1\s+REG_DWORD\s+0x1', reg_text):
    findings.append({'rule': 'smbv1_enabled'})
result = {'findings': findings, 'finding_count': len(findings)}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
print(json.dumps(result, ensure_ascii=False))
PY
```

参数就地说明：`.rhosts`/`/etc/hosts.equiv` 条目只保存行号与短哈希，避免回显真实主机与用户；`LmCompatibilityLevel < 5` 或缺失标 NTLMv1 未收紧；`SMB1=0x1` 标 SMBv1 仍启用；脚本不判断条目是否为合法集群信任，须结合资产与维护台账复核。

## 预期输出或字段样例

BSM 可读 token 合成样例：

```text
header,<TIME>,<HOSTNAME>,lo_login,<EVENT_ID>
subject,<USER_ID>,<USER_ID>,<USER_ID>,<USER_ID>,<HOSTNAME>
return,Success,0
```

旧版 Windows 事件字段合成样例：

```text
EventID=624  Source=Security  TimeGenerated=<TIME>  TargetUserName=<USER_ID>  SubjectUserName=<USER_ID>
EventID=692  Source=Security  TimeGenerated=<TIME>  Description=<WRITE_CARD_VERIFY>
```

基线核对合成输出：

```json
{"findings": [{"rule": "rhosts_trust_entry", "line": 3, "entry_hash": "<HASH>"}, {"rule": "ntlmv1_not_restricted", "LmCompatibilityLevel": 2}], "finding_count": 2}
```

## 失败或空结果判据

- `audit query` 显示审计未运行或 `flags` 为空：审计覆盖缺口，不能写「无异常」；先按变更流程评估启用审计的兼容性，不在检查中直接启停。
- `binaudit`/`praudit`/`auditreduce` 解析失败：trail 损坏、版本不匹配或权限不足；改用对应版本工具与授权副本，结论写「未核实（解析失败）」。
- 旧 Windows 事件日志为空或 `.evt` 无法用 `wevtutil` 读取：`wevtutil` 不支持 Windows 2000/2003 的 `.evt` 格式，须用当期版本工具或离线转换，空输出不等于无事件。
- 692 等事件号含义不明：按现场 Windows 版本事件描述核对后再写规则；不可直接套用现代 4720/4732 语义。
- 无原生 WEF：Windows 2000/2003 不支持 WEF，须核对第三方 syslog 代理或集中采集器的覆盖与时钟同步，不能把「未配置 WEF 订阅」判为「日志未集中」。
- 注册表值缺失：不同版本的 SMBv1 与 NTLM 策略位置/默认行为不同，缺失标「按版本核对」，不直接判为已禁用或已启用。

## 对应事件与日志字段

| 平台 | 事件/类型标识 | 关键字段 | 用途与核对说明 |
| --- | --- | --- | --- |
| AIX audit | `AUTH_login`、`AUTH_checkpass`、`FILE_open` 等（以 `/etc/security/audit/events` 核对） | `time`、`user`、`pid`、`command`/`argv`、`object`、`status`、`audit class` | 登录、认证与文件访问审计；配置与事件名按版本核对 |
| Solaris BSM | `lo_login`、`su`、`execve`、`open`、`chmod`、`chown`（按版本核对） | `header` token、`auid`、`euid`、`uid`、`pid`、`argv`、`path`、`return`、`error` | 跨进程与文件访问追踪；`auid` 保留原始登录者 |
| HP-UX Auditing | 审计事件类与 `<EVENT_ID>`（写卡时核对） | `time`、`user`、`event_type`、`object`、`result` | 登录与特权操作审计；命令与日志路径按版本手册核对 |
| 旧版 Windows Security | **624**（用户账户创建）、**692**（含义写卡时核对）、以及 628/632/642/672/680 等旧事件号（按版本核对） | `TargetUserName`、`SubjectUserName`、`TargetDomainName`、`TimeGenerated`、`EventID`、`Description` | 账户与认证变更；现代对应 4720/4732/4624/4625 等须建立映射表 |
| 集中与基线 | WEF/syslog 转发、`.rhosts`、`/etc/hosts.equiv`、`LmCompatibilityLevel`、`SMB1` | `forwarder_id`、`collector_time`、`original_time`、`trust_entry_hash`、`registry_value`、`baseline_version` | 集中覆盖、时钟偏差与旧协议暴露面核对；只留哈希与占位符 |

## 规则方向与误报对照

- 规则方向：
  1. 审计配置退化：AIX `start`/`classes` 缩减、Solaris `flags`/`naflags` 缩减、HP-UX 审计停用、旧 Windows 审核策略被清除，且无变更工单。
  2. 认证与特权异常：旧 Windows **624** 建号或 **692** 等特权/组事件发生在非维护窗口；BSM `su`/`execve` 与 `auid` 原始登录者不一致的高权限命令。
  3. 旧信任与弱协议暴露：`.rhosts`/`hosts.equiv` 存在未批准条目；`LmCompatibilityLevel < 5`、SMBv1 启用或 rlogin/rsh 服务监听。
  4. 集中链路中断：旧系统 syslog 代理或采集器断流、时钟跳变，导致集中日志与本地 trail 时间线不一致。
- 误报与调优：集群/HPC 批处理依赖 `.rhosts` 与 rsh、旧业务应用依赖 SMBv1 或 NTLMv1、合规扫描与备份账号会生成大量账户事件；须结合资产清单与例外审批 `<TICKET_ID>` 分级并安排补偿控制（微隔离、跳转机、只读镜像）；不同系统审计事件量差异大，按主机单独建基线。本卡未在真实 AIX/Solaris/HP-UX/旧 Windows 运行，规则未实测，证据状态为 `文档核对`。

## 来源与许可

- 来源：IBM AIX《Security Guide》audit 子系统与 `/etc/security/audit/config` 文档；Oracle Solaris《Auditing in Oracle Solaris》`/etc/security/audit_control`、`auditreduce(1M)`、`praudit(1)` 文档；HP-UX Auditing 公开文档口径；Microsoft Windows 旧版安全事件与 `LmCompatibilityLevel`、SMBv1 禁用文档；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-109`。
- 版本与取得时间：按各平台通用公开文档口径核对，未取得现场版本手册与真实审计 trail；取得时间 2026-12-24。
- 许可：各厂商文档归各自发布方所有，按公开引用口径核对；本卡项目补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权旧 Unix/Windows 主机的只读审计与基线核对；不启停审计、不修改配置或注册表、不启用旧协议；字段与事件号以现场版本手册核对。
- 证据状态：文档核对。

## 证据状态

证据状态：文档核对。命令与字段依据各平台公开文档静态核对，未在真实 AIX/Solaris/HP-UX 或旧版 Windows 运行；HP-UX 工具语法、692 事件含义与 `<EVENT_ID>` 须写卡时核对。
