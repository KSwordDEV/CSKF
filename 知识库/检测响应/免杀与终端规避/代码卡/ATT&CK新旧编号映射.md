# ATT&CK 新旧编号映射：Defense Evasion 拆分、T1685 与库内核对

本文对应 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)「待补齐范围与后续演化」中的「ATT&CK 编号演进」行，整理 ATT&CK v19/v20 期间 Defense Evasion 拆分出的 Stealth / Defense Impairment 战术口径、T1685 及其子技术，以及库内已见到的 T1684 / T1682 / T1683 / T1686 等新编号线索，并说明本库既有代码卡与映射文档如何引用新旧编号、批量改旧卡时需要注意什么。

证据状态：**文档核对**。本文只核对库内已归档的 MITRE ATT&CK 页面、STIX 摘录、SigmaHQ 规则标签、本库代码卡与检测映射文档；未实时访问 MITRE 站点，未修改任何旧卡、Sigma 原文或归档页面，未在隔离靶场运行样本或验证告警。所有「库内未归档」项写卡时必须再核对 MITRE 更新页，不得凭记忆补名称或旧编号。

## 1. 目标、范围与核对口径

### 1.1 要解决的问题

1. 库内到底归档了哪些 MITRE ATT&CK 页面或数据，其中哪些能证明 Defense Evasion 已拆分、T1685 已启用、T1684 / T1682 / T1683 实际出现；
2. T1685 的父技术、子技术、战术与检测策略在归档页面中是什么；
3. 新旧编号与库内旧卡、检测映射、Sigma 标签之间有哪些**已核对**对应关系，哪些只能标为「库内未归档，写卡时核对 MITRE 更新页」；
4. 本库既有代码卡引用新旧编号的习惯有哪几类，批量修改旧卡时怎样避免把旧编号、战术名与上游原文一起误改。

### 1.2 核对口径

- **只以库内归档为准**：先检索 `知识库/参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/` 的网页转换稿与原始 HTML，再核对库内 STIX 摘录、SigmaHQ 归档规则、本库代码卡与检测映射文档。
- **区分编号层级**：technique ID（如 `T1685`）、sub-technique ID（如 `T1685.005`）、tactic ID/名称（如 `TA0005` / `Stealth`、`TA0112` / `Defense Impairment`）分别记录，不混用。
- **区分证据强度**：归档 MITRE 页面直接写出的内容标为「归档页面直接核对」；库内 Sigma 标签、卡片旁注或 STIX 摘录提供的线索单独标为「库内交叉证据」；没有库内依据的一律写「库内未归档，写卡时核对 MITRE 更新页」。
- **不凭记忆补全**：不写出库内未出现的父技术名称、子技术名称或旧编号对应；不以名称相似推定 1:1 替换。

## 2. 库内归档检索结果

### 2.1 MITRE-ATTACK 目录实际归档内容

`知识库/参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/` 只有以下 9 个技术页（`网页转换稿/` 与 `原始HTML/` 同名成对保存），**没有** T1684、T1682、T1683 页面，也**没有**单独的 Stealth 或 Defense Impairment 战术页：

| 归档页面 | 转换稿 | 原始 HTML | 检索到的战术/新编号线索 |
| --- | --- | --- | --- |
| T1003 OS Credential Dumping | [T1003.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1003.md) | [T1003.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1003.html) | HTML 战术：`TA0006` Credential Access、`TA0008` Lateral Movement |
| T1021 Remote Services | [T1021.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1021.md) | [T1021.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1021.html) | HTML 战术：`TA0008` Lateral Movement |
| T1027 Obfuscated Files or Information | [T1027.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1027.md) | [T1027.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1027.html) | HTML 战术：`TA0005` = **Stealth** |
| T1053 Scheduled Task/Job | [T1053.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1053.md) | [T1053.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1053.html) | HTML 战术：`TA0002` Execution、`TA0003` Persistence、`TA0004` Privilege Escalation |
| T1055 Process Injection | [T1055.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1055.md) | [T1055.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1055.html) | HTML 战术：`TA0004` Privilege Escalation、`TA0005` = **Stealth** |
| T1071 Application Layer Protocol | [T1071.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1071.md) | [T1071.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1071.html) | HTML 战术：`TA0011` Command and Control |
| T1218 System Binary Proxy Execution | [T1218.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1218.md) | [T1218.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1218.html) | HTML 战术：`TA0005` = **Stealth** |
| T1566 Phishing | [T1566.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1566.md) | [T1566.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1566.html) | 正文引用 `T1684.002`（Email Spoofing）；HTML 战术：`TA0001` Initial Access |
| T1685 Disable or Modify Tools | [T1685.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1685.md) | [T1685.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1685.html) | HTML 战术：`TA0112` = **Defense Impairment**；子技术 `T1685.001`–`T1685.007`；检测策略 `DET0497` |

归档目录说明与许可见 [MITRE-ATTACK/README.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/README.md) 与 [LICENSE.txt](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/LICENSE.txt)。

### 2.2 库内 STIX 摘录

库内另有 4 份 ATT&CK STIX 相关 JSON，可直接核对 `kill_chain_phases` 中的新战术短名：

| 文件 | 位置 | 能核对到的新战术短名 |
| --- | --- | --- |
| `enterprise-attack-20.1-selected.json` | [行为规避与环境指纹/上游原文/MITRE-ATTACK-STIX](../../终端检测机制深挖/行为规避与环境指纹/上游原文/MITRE-ATTACK-STIX/enterprise-attack-20.1-selected.json) | 15 个 attack-pattern：`T1027`、`T1027.010`、`T1036`、`T1134`、`T1134.004`、`T1497`、`T1497.001`/`.002`/`.003` 为 `stealth`；`T1553`、`T1553.005` 为 `defense-impairment` |
| `derived/attack-patterns-selected.json` | [投递格式与恶意附件/上游原文/attack-stix-data](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/上游原文/attack-stix-data/derived/attack-patterns-selected.json) | `T1027` 系列与 `T1218` 系列为 `stealth`；`T1204` 系列为 `execution`；`T1566` 系列为 `initial-access` |
| `enterprise-attack-aitm-excerpt.json` | [反向代理钓鱼与AiTM/上游原文/attack-stix-data](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/反向代理钓鱼与AiTM/上游原文/attack-stix-data/enterprise-attack-aitm-excerpt.json) | `T1566` 描述中引用 `T1684.002`（Email Spoofing） |
| `enterprise-techniques-subset.json` | [云身份与OAuth滥用/上游原文/attack-stix-data](../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/enterprise-techniques-subset.json) | `T1078.004`（Cloud Accounts）的 `kill_chain_phases` 含 `stealth`；不含 T1685 页面 |

### 2.3 库内 SigmaHQ 归档规则的标签现状

对 `知识库/检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/` 做静态检索，结果如下（只按文件与标签出现计数，未运行规则）：

| 标签片段 | 含该标签的规则数 | 说明 |
| --- | --- | --- |
| `attack.defense-evasion` | 0 | 归档提交中已无旧战术标签 |
| `attack.stealth` | 55 | 新 Stealth 战术标签已用于大量规则 |
| `attack.defense-impairment` | 40 | 新 Defense Impairment 战术标签已用于防御削弱类规则 |
| `attack.t1562`（含 `.x`） | 0 | 归档提交中已无 T1562 系列旧标签 |
| `attack.t1685`（含子技术） | 22 | 其中直接见到 `.001` 2 条、`.002` 3 条、`.005` 1 条、`.006` 1 条 |
| `attack.t1686`（含子技术） | 6 | `attack.t1686` 3 条、`attack.t1686.001` 3 条 |
| `attack.t1070`（含子技术） | 4 | `attack.t1070` 1 条、`attack.t1070.004` 1 条、`attack.t1070.006` 2 条 |

> 上述计数来自库内固定提交的 SigmaHQ 原文，只证明该批规则已迁移标签；不等于 MITRE 官方已给出全部新旧编号的逐项映射表。规则原文不改写，作为上游证据保留。

## 3. 战术层变化：Stealth 与 Defense Impairment

### 3.1 归档证据

| 战术 ID | 归档中的名称 | 归档证据 | 说明 |
| --- | --- | --- | --- |
| `TA0005` | **Stealth** | [T1027.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1027.html)、[T1055.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1055.html)、[T1218.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1218.html) 的技术页战术字段均为 `TA0005` Stealth；[T1134.html](../../../身份权限/凭据获取与身份攻击/令牌与权限模型/上游原文/mitre-attack-cti/T1134.html) 同为 `TA0005` Stealth；STIX 20.1 摘录使用 `stealth` | 库内卡片在正文中也出现「Stealth（TA0005，旧称 Defense Evasion）」写法，见 [注入/CreateRemoteThread加载DLL.md](注入/CreateRemoteThread加载DLL.md) 的 ATT&CK 回填段 |
| `TA0112` | **Defense Impairment** | [T1685.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1685.html) 的 Tactic 字段为 `TA0112` Defense Impairment；该页检测策略 `DET0497` 名称即 “Detection of Defense Impairment through Disabled or Modified Tools across OS Platforms.” | 库内 T1685 页面归档于 2026-12-20，页面版本标记为 v20 版本页 |

### 3.2 拆分不是把所有 Defense Evasion 改名为 Defense Impairment

归档页面和 STIX 20.1 摘录显示两类去向并存：

- **仍归入 Stealth**：`T1027`、`T1027.010`、`T1036`、`T1134`、`T1134.004`、`T1055`、`T1218`、`T1497` 系列等在归档 HTML/STIX 中仍是 `TA0005` / `stealth`。
- **归入 Defense Impairment**：`T1685`（`TA0112`）与 STIX 20.1 摘录中的 `T1553`、`T1553.005` 为 `defense-impairment`。

因此批量改旧卡时，**不能**把「Defense Evasion」一律替换成「Defense Impairment」，也不能把 `TA0005` 一律改成 `TA0112`；必须先看该技术在新页面中的战术字段。

### 3.3 v19/v20 官方变更说明的归档缺口

库内当前能直接核对的是 v20 技术页（如 T1685、T1027、T1055、T1218、T1566）与 `enterprise-attack-20.1-selected.json` 摘录；**MITRE 官方 v19/v20 版本说明页、完整 technique 迁移/废弃清单库内未归档**。需要逐条确认「哪个旧编号在哪个版本拆到哪个新编号」时，写卡阶段必须联网核对 MITRE 更新页/版本历史页，不在本页凭推测补全。

## 4. T1685 页面核对结果

### 4.1 页面元数据与战术

归档 [T1685.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1685.md)（原始 HTML [T1685.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1685.html)）核对到：

- 标题：**Disable or Modify Tools**；技术 ID：`T1685`；
- 页面版本：`1.0`，创建 `14 April 2026`，最后修改 `11 September 2026`；页面版本链接指向 `/versions/v20/techniques/T1685/`；
- 战术：`TA0112` **Defense Impairment**；
- 子技术：`T1685.001`–`T1685.007` 共 7 个；
- 检测策略：`DET0497`，分析项 `AN1369`–`AN1374`、`AN2044`，覆盖 Windows/Linux/macOS、云控制面、容器、网络设备与虚拟化层工具/日志削弱与遥测缺失；
- 缓解：`M1047`（Audit）、`M1042`、`M1038`、`M1022`、`M1024`、`M1054`、`M1018` 等页面已列项。

### 4.2 T1685 子技术与旧编号对应状态

| 新编号 | 归档英文名 | 中文释义（补写） | 库内交叉证据 | 旧编号对应状态 |
| --- | --- | --- | --- | --- |
| `T1685.001` | Disable or Modify Windows Event Log | 禁用或修改 Windows 事件日志 | [win_security_disable_event_auditing.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_disable_event_auditing.yml) 与 [win_security_disable_event_auditing_critical.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_disable_event_auditing_critical.yml) 标签含 `attack.t1685.001`；库内 [术语表](../../../网络流量/控制通道与远程任务/代码卡/术语表.md) 仍以 `T1562.002`（Impair Defenses: Disable or Modify Windows Logging）记录 Windows 日志削弱 | 库内存在 `T1562.002` 旧写法与 `T1685.001` 新标签的相邻证据，但 MITRE 官方逐项对应说明**库内未归档，写卡时核对 MITRE 更新页**；注意名称也不完全一致（Windows Event Log vs Windows Logging） |
| `T1685.002` | Disable or Modify Cloud Log | 禁用或修改云日志 | [云审计日志弱化验证.md](../../../网络流量/控制通道与远程任务/代码卡/云审计日志弱化验证.md) 明写旧编号 `T1562.008`（Disable or Modify Cloud Logs）与 Sigma 标签 `attack.t1685.002`；[aws_cloudtrail_disable_logging.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/cloud/aws/cloudtrail/aws_cloudtrail_disable_logging.yml)、[aws_config_disable_recording.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/cloud/aws/cloudtrail/aws_config_disable_recording.yml) 均标 `attack.t1685.002` | **库内卡片与 Sigma 规则交叉核对**：`T1562.008` → `T1685.002`（仍建议写卡时以 MITRE 当前页复核） |
| `T1685.003` | Modify or Spoof Tool UI | 修改或伪造工具界面 | 归档页列出该子技术；库内未检索到旧编号或 Sigma 子技术标签证据 | **库内未归档，写卡时核对 MITRE 更新页** |
| `T1685.004` | Disable or Modify Linux Audit System Log | 禁用或修改 Linux 审计系统日志 | [lnx_auditd_auditing_config_change.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/path/lnx_auditd_auditing_config_change.yml)、[lnx_auditd_logging_config_change.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/path/lnx_auditd_logging_config_change.yml) 只标父技术 `attack.t1685`；[Linux审计与eBPF遥测限制验证.md](../../../网络流量/控制通道与远程任务/代码卡/Linux审计与eBPF遥测限制验证.md) 仍使用旧编号 `T1562.007`（Disable or Modify Linux Audit System） | 旧编号与新子技术的官方对应关系**库内未归档，写卡时核对 MITRE 更新页**；库内规则只足以证明它属于 T1685 父技术 |
| `T1685.005` | Clear Windows Event Logs | 清除 Windows 事件日志 | [事件日志清理验证脚本.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/事件日志清理验证脚本.md) 明写清单行 `T1070.001`（Clear Windows Event Logs）与 Sigma 标签 `attack.t1685.005` 的对应待核对；[win_security_audit_log_cleared.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_audit_log_cleared.yml) 标 `attack.t1685.005` | **库内卡片与 Sigma 规则交叉核对**：`T1070.001` → `T1685.005`（卡片原文已注明写卡时再核对，保留该保留意见） |
| `T1685.006` | Clear Linux or Mac System Logs | 清除 Linux/macOS 系统日志 | [lnx_auditd_clean_disable_dmesg_logs_via_syslog.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/syscall/lnx_auditd_clean_disable_dmesg_logs_via_syslog.yml) 标 `attack.t1685.006`；[Linux审计与eBPF遥测限制验证.md](../../../网络流量/控制通道与远程任务/代码卡/Linux审计与eBPF遥测限制验证.md) 使用旧编号 `T1070.002`（Clear Linux or Mac System Logs） | 库内存在旧写法 `T1070.002` 与新标签 `.006` 的相邻证据；MITRE 逐项映射说明**库内未归档，写卡时核对 MITRE 更新页** |
| `T1685.007` | Impair Autonomous Defenses | 削弱自主防御 | 归档页列出该子技术；库内未检索到旧编号或 Sigma 子技术标签证据 | **库内未归档，写卡时核对 MITRE 更新页** |

### 4.3 旧编号与新编号关系汇总（只列库内可见证据）

| 旧写法（库内出现处） | 新写法/新标签（库内可见） | 关系判定 | 写卡处理 |
| --- | --- | --- | --- |
| `T1562.001` Impair Defenses: Disable or Modify Tools（AMSI/ETW/ntdll 卡与术语表） | `T1685` Disable or Modify Tools（归档父技术同名） | 父技术名称相同，但 T1685 已拆出 `.001`–`.007` 子技术；官方是否把 `T1562.001` 直接迁为 `T1685` 或其某个子技术，**库内未归档，写卡时核对 MITRE 更新页** | 旧卡保留 `T1562.001` 主编号时旁注 T1685 新父技术与待核对状态，不做自动替换 |
| `T1562.008` Disable or Modify Cloud Logs（云审计日志弱化验证卡） | `T1685.002` + `attack.defense-impairment` | 库内卡片与 3 条云审计 Sigma 规则交叉一致 | 可双写 `T1562.008` / `T1685.002`，注明核对日期与来源 |
| `T1070.001` Clear Windows Event Logs（事件日志清理验证脚本） | `T1685.005` | 库内卡片与 Sigma 规则交叉一致 | 可双写 `T1070.001` / `T1685.005`，保留卡片原有待核对说明 |
| `T1070.002` Clear Linux or Mac System Logs（Linux 审计与 eBPF 遥测限制验证卡） | `T1685.006` | 库内卡片与 1 条 Linux Sigma 规则相邻一致；归档页名称一致 | 写卡时以 MITRE 更新页确认后双写 |
| `T1562.002` Disable or Modify Windows Logging（术语表） | `T1685.001` Disable or Modify Windows Event Log | 名称与粒度存在差异；仅 Sigma 标签相邻证据 | **库内未归档，写卡时核对 MITRE 更新页** |
| `T1562.007` Disable or Modify Linux Audit System（Linux 审计卡） | `T1685.004` Disable or Modify Linux Audit System Log | 归档页有 `.004`，但库内规则只标父技术 `attack.t1685`；旧编号到新子技术对应未归档 | **库内未归档，写卡时核对 MITRE 更新页** |
| `T1562.004` Disable or Modify System Firewall（术语表） | `T1686` / `attack.t1686`（Sigma 标签） | [lnx_auditd_disable_system_firewall.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/service_stop/lnx_auditd_disable_system_firewall.yml) 的 references 仍指向 Atomic Red Team `atomics/T1562.004/`，tags 为 `attack.defense-impairment` + `attack.t1686`；库内无 T1686 MITRE 页面 | 只作为库内标签线索；T1686 名称、父/子关系与旧编号对应**库内未归档，写卡时核对 MITRE 更新页** |

## 5. T1684 / T1682 / T1683 及其他新编号

| 编号 | 库内归档/检索结果 | 能核对到的内容 | 不能确认的内容（写卡处理） |
| --- | --- | --- | --- |
| `T1684` | MITRE-ATTACK 目录**没有** T1684 页面；仅在 [T1566.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1566.md) 正文与两份 STIX 摘录的 `T1566` 描述中以子技术链接出现 | `T1684.002` 名称 **Email Spoofing**，作为 `T1566` Phishing 描述中的关联技术被引用 | T1684 父技术名称、完整子技术清单与旧编号对应：**库内未归档，写卡时核对 MITRE 更新页** |
| `T1682` | 归档 MITRE 页面、STIX 摘录、SigmaHQ 规则与库内卡片中均未检索到 ATT&CK 语境引用（零星字符串命中来自论坛页面元素 ID，与 ATT&CK 无关） | 无 | 名称、战术与旧编号对应全部**库内未归档，写卡时核对 MITRE 更新页**；不得根据编号猜测名称 |
| `T1683` | 同上，MITRE 归档页、STIX、Sigma 规则中均无 ATT&CK 语境引用 | 无 | 名称、战术与旧编号对应全部**库内未归档，写卡时核对 MITRE 更新页**；不得根据编号猜测名称 |
| `T1686` / `T1686.001` | MITRE-ATTACK 目录**没有** T1686 页面；SigmaHQ 归档规则有 6 条标签证据（`attack.t1686` 3 条、`attack.t1686.001` 3 条） | 见 [lnx_auditd_modify_system_firewall.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/execve/lnx_auditd_modify_system_firewall.yml)、[lnx_auditd_disable_system_firewall.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/service_stop/lnx_auditd_disable_system_firewall.yml)、[lnx_auditd_bpfdoor_port_redirect.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/execve/lnx_auditd_bpfdoor_port_redirect.yml)、[aws_cloudtrail_bucket_block_public_access_weakened.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/cloud/aws/cloudtrail/aws_cloudtrail_bucket_block_public_access_weakened.yml)、[aws_cloudtrail_new_acl_entries.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/cloud/aws/cloudtrail/aws_cloudtrail_new_acl_entries.yml)、[aws_cloudtrail_new_route_added.yml](../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/cloud/aws/cloudtrail/aws_cloudtrail_new_route_added.yml) | 父/子技术名称、战术归属与旧编号对应**库内未归档，写卡时核对 MITRE 更新页**；可引用 Sigma 标签作为“库内已有新标签”的事实，不据此自造名称 |
| `T1553` / `T1553.005` | STIX 20.1 摘录与 `enterprise-attack-20.1-selected.json` 中编号未变 | `kill_chain_phases` 为 `defense-impairment`，不是 `stealth` | 只证明该摘录中的战术属于 Defense Impairment；如果要写旧战术，需按 MITRE 页面核对 |
| `T1027` / `T1036` / `T1134` / `T1218` / `T1497` | 归档 HTML 与 STIX 20.1 / selected 摘录中编号未变 | 战术为 `TA0005` / `stealth` | 编号不需改，旧卡如写「Defense Evasion」应改成「Stealth（TA0005，旧称 Defense Evasion）」并在核对后注明日期 |

> 结论：当前库内**不能**为 T1682、T1683、T1684（父技术）给出可信名称或旧编号映射；相关卡、术语表与检测映射必须原样保留待核对标记，不得把猜测写进正式文档。

## 6. 本库既有代码卡如何引用新旧编号

### 6.1 已见写法分类

| 写法类型 | 代表文件 | 当前写法 | 判读 |
| --- | --- | --- | --- |
| 旧编号 + 旧战术名 | [规避/AMSI/AmsiScanBuffer补丁.md](规避/AMSI/AmsiScanBuffer补丁.md)、[规避/ETW/EtwEventWrite补丁.md](规避/ETW/EtwEventWrite补丁.md)、[规避/hook/ntdll重映射解除钩子.md](规避/hook/ntdll重映射解除钩子.md) | `T1562.001` + “战术 Defense Evasion/TA0005” | 编号与战术名均按写卡时页面核对；与当前 T1685 归档页的 `TA0112` 口径不一致，后续修订应旁注新编号/新战术，不能只改名不核对 |
| 编号沿用 + 新战术名 | [注入/CreateRemoteThread加载DLL.md](注入/CreateRemoteThread加载DLL.md)、[注入/ProcessGhosting.md](注入/ProcessGhosting.md) | `T1055.001`/`T1055` + “Stealth（TA0005，旧称 Defense Evasion）” | 技术编号未变，仅战术改名，可作为战术写法参考 |
| 旧编号为主 + 旁注新 Sigma 标签待核对 | [事件日志清理验证脚本.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/事件日志清理验证脚本.md) | 清单行 `T1070.001`；ATT&CK 回填段写明库内 Sigma 标签为 `attack.t1685.005`，并要求写卡时对照库内映射与 MITRE 当前页 | 保留追溯与不确定性，适合作为「旧卡已有注记」的样板 |
| 旧编号为主 + 明写演进说明 | [云审计日志弱化验证.md](../../../网络流量/控制通道与远程任务/代码卡/云审计日志弱化验证.md) | 开头写 `T1562.008`，同时写库内 Sigma 标签 `attack.t1685.002`、`attack.defense-impairment`，并在「ATT&CK 编号演进说明」小节记录对应关系 | 新旧编号与战术标签同时出现，但明确各自来源，避免误读 |
| 新战术标签随上游 Sigma 出现 | [ld.so.preload与LD_PRELOAD劫持.md](../../../网络流量/控制通道与远程任务/代码卡/ld.so.preload与LD_PRELOAD劫持.md) | `T1574.006` 的战术列表按归档 Sigma 标签写 Persistence、Privilege Escalation、Execution、Stealth | 编号与战术均核对过库内规则与页面，不是简单替换 |
| 术语表/映射表仍用旧编号 | [术语表](../../../网络流量/控制通道与远程任务/代码卡/术语表.md)、[检测映射-C2网络.md](检测映射-C2网络.md)、[检测映射-主机与内存.md](检测映射-主机与内存.md) | 术语表与 D16 表 3.6 使用 `T1562.001`、`T1562.002`、`T1562.004`、`T1070`、`T1070.001`；D15 使用 `T1048.002`、`T1567.002` 等外传编号 | 映射表是旧卡兼容的引用面；改动时需要与卡片、Sigma 标签一起核对，不能只改一处 |
| 上游归档规则已迁到新标签 | SigmaHQ 原文规则 | 0 条 `attack.defense-evasion` / `attack.t1562`，40 条 `attack.defense-impairment`，55 条 `attack.stealth`，22 条 `attack.t1685` 系列 | 上游原文只读；本库文档引用时说明它来自归档提交，不回头修改上游文件 |

### 6.2 写卡时的引用约定

1. **主编号**写该卡行为最直接对应的 technique/sub-technique ID；
2. **战术**写当前页面战术名（如 `Stealth` 或 `Defense Impairment`），旧称放括号并标「旧称」；
3. **新旧双写**只在库内有交叉证据时使用，格式如：`T1070.001（旧写法，Clear Windows Event Logs）↔ T1685.005（库内归档 T1685 子技术；Sigma 标签 attack.t1685.005）`；
4. **无依据不写**：无法核对时写成：`T1684（库内未归档，写卡时核对 MITRE 更新页）`，不要留空，也不要自造名称；
5. **来源与许可段**保留 MITRE 版权声明与核对日期，归档页面链接使用库内相对路径。

## 7. 批量改旧卡的注意事项

旧卡批量修订以「核对后小批改、保留旧编号、上游原文不动」为原则，不做全文搜索替换：

1. **先盘点、后修改**：先只读检索本库中的 `T1562`、`T1070`、`T1685`、`T1686`、`T1682`、`T1683`、`T1684`、`TA0005`、`TA0112`、`Defense Evasion`、`Stealth`、`Defense Impairment`，按「库内自写正文 / 上游原文 / 归档页面 / Sigma 原文」四类分清单；只修改库内自写正文与映射表。
2. **不改上游原文与归档页**：`MITRE-ATTACK/` 的网页转换稿与原始 HTML、STIX JSON、SigmaHQ 规则均为上游原文，保持原样；需要表达新口径时写在本库补写文档或卡片补写段。
3. **不改数据契约与代码卡结构**：修订编号只改「对应检测观测」「来源与许可」「ATT&CK 回填」等文字位置，不破坏卡头、代码分段与固定四节。
4. **区分技术编号与战术名**：`T1055`、`T1027`、`T1218` 等只是战术名从 Defense Evasion 变为 Stealth；`T1685` / `T1686` 属于 Defense Impairment 拆分面；不得全局替换战术 ID。
5. **不假设父子一一对应**：`T1562.001` 与 `T1685` 父技术同名并不意味着 1:1 迁移；`T1070.001`、`T1070.002` 被收进 T1685 子技术，但原父技术 `T1070` 下仍有 `.003`/`.004`/`.006` 等未被 T1685 取代的编号（库内 Sigma 仍标 `T1070.004`、`T1070.006`）。不能把整个 T1070 家族改为 T1685。
6. **名称漂移要核对**：库内 `T1562.002` 写 “Disable or Modify Windows Logging”，归档 `T1685.001` 写 “Disable or Modify Windows Event Log”；`T1562.007` 与 `T1685.004` 名称相近但库内规则仅标父技术。批量改名前逐个核对 MITRE 更新页，并在改动记录里写核对日期。
7. **保留旧编号可追溯**：修订时在新编号旁保留旧编号（或相反），例如在表格中增加「旧编号」列；不要删除历史映射，否则旧卡与外部报告无法对齐。
8. **分批提交前做链接与布局校验**：每次小批修改后核对相对链接、归档路径与表格渲染；按仓库约定运行 `python 工具/kb.py validate-layout`，只修自己引入的问题。
9. **不要伪造证据状态**：编号核对属于**文档核对**；即使批量改完，也不能在卡上写「靶场实测」；没有实际打开 MITRE 页面核对的，保持「库内未归档，写卡时核对 MITRE 更新页」。
10. **与 D15/D16 同步**：若改动涉及 [检测映射-C2网络.md](检测映射-C2网络.md) 或 [检测映射-主机与内存.md](检测映射-主机与内存.md)，同步更新对应表和交叉引用，避免同一编号在不同文档口径不一致。

## 8. 写卡回填模板

- 有归档页面且核对到子技术：`T1685.005（Clear Windows Event Logs，库内归档 [T1685.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1685.md)；旧写法 T1070.001 见 [事件日志清理验证脚本.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/事件日志清理验证脚本.md)；战术 Defense Impairment/TA0112）`
- 有库内文献交叉证据但无归档页面：`T1685.002（Disable or Modify Cloud Log，归档页 T1685.md 子技术；旧写法 T1562.008 见云审计日志弱化验证卡；Sigma 标签 attack.t1685.002）`
- 仅有 Sigma 标签、无归档页面：`T1686（库内 SigmaHQ 规则标签 attack.t1686，T1686 页面库内未归档，写卡时核对 MITRE 更新页）`
- 战术已更名但技术未变：`T1055.001（Process Injection: Dynamic-link Library Injection；战术 Stealth/TA0005，旧称 Defense Evasion；战术 Privilege Escalation/TA0004）`
- 完全未核对：`T1684（库内未归档，写卡时核对 MITRE 更新页）`

## 9. 覆盖缺口与后续

- 库内没有 T1684、T1682、T1683 的 MITRE 页面，也没有 Stealth / Defense Impairment 战术页；仅凭本库无法补全它们的名称、定义与旧编号映射。
- 库内 SigmaHQ 规则已整体迁移到 `attack.defense-impairment` / `attack.stealth` 与 `attack.t1685` / `attack.t1686`，但规则标签不是 MITRE 官方迁移表，不能直接当作全部新旧编号映射。
- 旧卡中的战术名、术语表与 D16 表 3.6 仍存在旧写法；是否逐卡修订需要维护者按任务范围另开批次，本次只建立对照与核对规则。
- 后续联网核对时应优先抓取 MITRE ATT&CK 更新页/版本历史页、T1682/T1683/T1684/T1685/T1686 技术页与战术页，归档到同一 MITRE-ATTACK 目录后再回填本表。

## 来源与许可

### 库内归档与上游材料

- [MITRE-ATTACK/README.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/README.md) 与 [LICENSE.txt](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/LICENSE.txt)：© 2026 The MITRE Corporation，按归档许可使用；库内取得日期 2026-12-20。
- MITRE 页面：[T1685.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1685.md) / [T1685.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1685.html)、[T1566.md](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1566.md)、[T1027.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1027.html)、[T1055.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1055.html)、[T1218.html](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1218.html)、[T1134.html](../../../身份权限/凭据获取与身份攻击/令牌与权限模型/上游原文/mitre-attack-cti/T1134.html)；取得日期 2026-12-20。
- STIX 摘录：[enterprise-attack-20.1-selected.json](../../终端检测机制深挖/行为规避与环境指纹/上游原文/MITRE-ATTACK-STIX/enterprise-attack-20.1-selected.json)（20.1 选定摘录）、[attack-patterns-selected.json](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/上游原文/attack-stix-data/derived/attack-patterns-selected.json)、[enterprise-attack-aitm-excerpt.json](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/反向代理钓鱼与AiTM/上游原文/attack-stix-data/enterprise-attack-aitm-excerpt.json)；取得日期见各自目录说明。
- SigmaHQ 归档规则：`知识库/检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/` 下第 4、5 节列出的规则文件；上游许可与提交见该目录 README 与来源说明。

### 库内自写文档

- [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)：待补齐范围「ATT&CK 编号演进」行与交接约定；取得日期 2026-12-23。
- [检测映射-C2网络.md](检测映射-C2网络.md)、[检测映射-主机与内存.md](检测映射-主机与内存.md)：既有 ATT&CK 回填与检测映射口径；取得日期 2026-12-23。
- [数据契约](../../../../项目文档/数据契约.md)、[写作规范](../../../../项目文档/写作规范.md)：正文、出处与链接约定；取得日期 2026-12-23。
- 卡片与术语表：[AmsiScanBuffer补丁.md](规避/AMSI/AmsiScanBuffer补丁.md)、[EtwEventWrite补丁.md](规避/ETW/EtwEventWrite补丁.md)、[ntdll重映射解除钩子.md](规避/hook/ntdll重映射解除钩子.md)、[CreateRemoteThread加载DLL.md](注入/CreateRemoteThread加载DLL.md)、[ProcessGhosting.md](注入/ProcessGhosting.md)、[事件日志清理验证脚本.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/事件日志清理验证脚本.md)、[云审计日志弱化验证.md](../../../网络流量/控制通道与远程任务/代码卡/云审计日志弱化验证.md)、[Linux审计与eBPF遥测限制验证.md](../../../网络流量/控制通道与远程任务/代码卡/Linux审计与eBPF遥测限制验证.md)、[ld.so.preload与LD_PRELOAD劫持.md](../../../网络流量/控制通道与远程任务/代码卡/ld.so.preload与LD_PRELOAD劫持.md)、[术语表](../../../网络流量/控制通道与远程任务/代码卡/术语表.md)；取得日期 2026-12-23。

### 适用条件与许可

- 本文为项目原创补写，采用 MIT 许可；MITRE ATT&CK 名称、编号与页面内容版权归 The MITRE Corporation 所有，仅按归档许可与出处约定引用，不重新分发完整页面；SigmaHQ 规则按原目录登记的许可（DRL）引用，未复制或改写规则内容。
- 适用条件：库内离线核对与防御映射标注，不构成对任何具体攻击行为的指导；T1682/T1683/T1684/T1685.003/T1685.007/T1686 等在联网核对 MITRE 更新页前不得据本页补造名称或映射。

取得日期：2026-12-23。
