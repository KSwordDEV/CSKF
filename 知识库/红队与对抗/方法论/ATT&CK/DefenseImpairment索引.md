# Defense Impairment 战术专题索引（R-AUDIT-04）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-AUDIT-04` 行，在既有 EDR 削弱/BYOVD/内核回调材料基础上，对齐 ATT&CK `Defense Impairment` 战术（TA0112）的子技术索引，补**非 EDR 控制削弱**（日志、备份、防火墙、审计策略、安全代理停服）的机制、恢复与审计证据。既有材料见 [EDR对抗与终端监控](../../../检测响应/EDR对抗与终端监控/README.md)、[T1112 注册表篡改与终端遥测削弱注释](../../../检测响应/EDR对抗与终端监控/T1112-注册表篡改与终端遥测削弱注释.md)、[T1070 痕迹清理与时间戳篡改测试注释](../../../检测响应/EDR对抗与终端监控/T1070-痕迹清理与时间戳篡改测试注释.md) 与 [Windows审计证据](../../../检测响应/Windows审计证据/README.md)。

证据状态：**静态摘录**。本文只从固定提交 `mitre-attack/attack-stix-data` v20.2 的 `enterprise-attack/enterprise-attack.json` 与 2026-12-24 抓取的官方 HTML 摘录技术定义，未执行任何防御削弱、未修改日志/备份/防火墙/审计策略，也未在靶场验证恢复流程。授权靶场演练时每次改动须有回退配方与书面审批。

## 2. 机制与材料拆解

### 2.1 版本口径：T1562 已撤销，TA0112 与 T1685 系列为现行索引

固定提交 v20.2 的 `enterprise-attack/enterprise-attack.json`（55,674,127 字节，超过单文件 5 MB 上限，按规则未复制；对象类型 `x-mitre-tactic` 与 `attack-pattern`）中，战术 `TA0112` 原文：

> `The adversary is trying to break security mechanisms, pipelines, and tooling so defenders can't see or trust what's happening.`
> `Defense Impairment consists of techniques that degrade, disable, or undermine the effectiveness and trustworthiness of security controls and monitoring mechanisms. These techniques are characterized by direct interference with defensive systems.`

同一提交中 `T1562`（Impair Defenses）及 `T1562.001`–`T1562.013` 的 `revoked` 均为 `true`；官方页 [T1562.html](上游原文/文档/T1562.html) 仅 63 字节重定向存根 `<meta http-equiv="refresh" content="0; url=/techniques/T1685"/>`。旧编号迁移对照（写卡与回填检测映射时按此核对）：

| 旧 ID（v19.x 及更早，已撤销） | v20.2 现行 ID | 名称 |
| --- | --- | --- |
| `T1562` / `T1562.001` | `T1685` | Disable or Modify Tools（工具与代理停服、ETW/传感器篡改） |
| `T1562.002` / `T1562.005` | `T1685.001` / `T1685.005` | Disable or Modify Windows Event Log / Clear Windows Event Logs |
| `T1562.008` | `T1685.002` | Disable or Modify Cloud Log |
| `T1562.011` | `T1685.003` | Modify or Spoof Tool UI |
| `T1562.012` | `T1685.004` | Disable or Modify Linux Audit System Log |
| 日志清除（Linux/macOS） | `T1685.006` | Clear Linux or Mac System Logs |
| 自主防御削弱（新增） | `T1685.007` | Impair Autonomous Defenses |
| `T1562.004` / `T1562.007` / `T1562.013` | `T1686` 及 `T1686.001`–`.003` | Disable or Modify System Firewall（云/网络设备/Windows 主机防火墙） |
| 利用防御组件漏洞 | `T1687` | Exploitation for Defense Impairment |
| `T1562.009` | `T1688` | Safe Mode Boot |
| `T1562.010` | `T1689` | Downgrade Attack |
| `T1562.003` | `T1690` | Prevent Command History Logging |

> 库内旧文档若仍写 `T1562.*`，保留其历史出处，不直接改写；新增索引与检测映射统一使用 v20.2 ID。

### 2.2 TA0112 子技术索引（v20.2 完整清单）

| ID | 名称 | 本库归属与补写重点 |
| --- | --- | --- |
| `T1685` | Disable or Modify Tools | 安全代理停服、配置/注册表篡改、ETW 与传感器干扰；[T1685.html](上游原文/文档/T1685.html) |
| `T1685.001` | Disable or Modify Windows Event Log | 审计策略、EventLog 服务与通道配置；[T1685.001.html](上游原文/文档/T1685.001.html) |
| `T1685.002` | Disable or Modify Cloud Log | CloudTrail/CloudWatch/审计集成关闭；[T1685.002.html](上游原文/文档/T1685.002.html) |
| `T1685.003` | Modify or Spoof Tool UI | 伪造健康状态界面；[T1685.003.html](上游原文/文档/T1685.003.html) |
| `T1685.004` | Disable or Modify Linux Audit System Log | `auditd`/`auditctl`/`audit.rules`；[T1685.004.html](上游原文/文档/T1685.004.html) |
| `T1685.005` | Clear Windows Event Logs | 清空 System/Application/Security；[T1685.005.html](上游原文/文档/T1685.005.html) |
| `T1685.006` | Clear Linux or Mac System Logs | `/var/log/` 下日志清除；[T1685.006.html](上游原文/文档/T1685.006.html) |
| `T1685.007` | Impair Autonomous Defenses | 干扰自动化/自主防御；[T1685.007.html](上游原文/文档/T1685.007.html) |
| `T1686` | Disable or Modify System Firewall | 主机/网络防火墙；[T1686.html](上游原文/文档/T1686.html) |
| `T1686.001` | Cloud Firewall | 安全组/云防火墙规则；[T1686.001.html](上游原文/文档/T1686.001.html) |
| `T1686.002` | Network Device Firewall | 路由器/交换机 ACL 与安全区；[T1686.002.html](上游原文/文档/T1686.002.html) |
| `T1686.003` | Windows Host Firewall | 配置文件与规则；[T1686.003.html](上游原文/文档/T1686.003.html) |
| `T1687` | Exploitation for Defense Impairment | 利用安全软件漏洞削弱防御；[T1687.html](上游原文/文档/T1687.html) |
| `T1688` | Safe Mode Boot | BCD 修改与安全模式启动；[T1688.html](上游原文/文档/T1688.html) |
| `T1689` | Downgrade Attack | 降级脚本/协议绕过日志与校验；[T1689.html](上游原文/文档/T1689.html) |
| `T1690` | Prevent Command History Logging | `HISTFILE`/`HISTCONTROL` 等命令历史；[T1690.html](上游原文/文档/T1690.html) |
| 同战术其他技术 | `T1112`、`T1207`、`T1222.*`、`T1484.*`、`T1553.*`、`T1556.*`、`T1578.*`、`T1599.*`、`T1600.*`、`T1601.*`、`T1647`、`T1666` | 注册表/权限/策略/信任/云基础设施等通用削弱面，按 v20.2 `kill_chain_phases: defense-impairment` 归类 |

相邻备份削弱：`T1490`（Inhibit System Recovery）在 v20.2 属 Impact 战术而非 TA0112，原文见 [T1490.html](上游原文/文档/T1490.html)：「Adversaries may delete or remove built-in data and turn off services designed to aid in the recovery of a corrupted system to prevent recovery.」本文按专题需求一并纳入恢复与审计证据核对。

### 2.3 非 EDR 控制削弱的机制、恢复与审计证据

| 控制面 / ID | 上游机制摘录（v20.2 原文要点） | 恢复动作（授权靶场） | 必备审计证据 |
| --- | --- | --- | --- |
| Windows 事件日志与审计策略 `T1685.001`/`.005` | [T1685.001.html](上游原文/文档/T1685.001.html)：「An audit policy, maintained by the Local Security Policy (`secpol.msc`), defines which system events the EventLog service logs.」[T1685.005.html](上游原文/文档/T1685.005.html) 列举 `wevtutil cl system/application/security` 与 `Remove-EventLog` | 从基线重新导入 `Audit Policy`/`Advanced Audit Policy Configuration`，恢复 EventLog 服务启动类型，按离线归档补齐缺失窗口说明 | 修改前后 `auditpol /get /category:*` 输出、EventLog 服务配置、Windows Security `4719`（审计策略变更）、`1102`（日志清除）、转发端缺口记录 |
| Linux 审计与系统日志 `T1685.004`/`.006`/`T1690` | [T1685.004.html](上游原文/文档/T1685.004.html)：「`auditd` ... governed by the parameters set in the `audit.conf` configuration file」；规则来自 `auditctl` 与 `/etc/audit/audit.rules`。[T1690.html](上游原文/文档/T1690.html) 指向 `HISTFILE`/`HISTCONTROL` | 从配置管理恢复 `/etc/audit/audit.rules` 与 `audit.conf`，重启 `auditd`，恢复日志轮转与远程转发 | 规则文件哈希与差异、`auditctl -l` 输出、`/var/log/audit/audit.log` 缺口与 `service`/`systemd` 单元变更记录 |
| 云日志 `T1685.002` | [T1685.002.html](上游原文/文档/T1685.002.html)：「in AWS an adversary may disable CloudWatch/CloudTrail integrations ... removing any associated SNS topics, disabling multi-region logging, or disabling settings that validate and/or encrypt log files」 | 按 IaC 重建日志集成、多区域记录、日志加密与校验开关 | 云审计 `StopLogging`/`DeleteTrail`/`PutEventSelectors`/`UpdateTrail` 事件、配置快照哈希、日志聚合端缺口 |
| 防火墙 `T1686`/`.001`/`.002`/`.003` | [T1686.003.html](上游原文/文档/T1686.003.html)：「disabling the Windows host firewall entirely, suppressing specific profiles (domain, private, public), or adding, deleting, and modifying firewall rules」；[T1686.001.html](上游原文/文档/T1686.001.html) 涉及安全组入站规则 | 从策略即代码恢复默认拒绝与允许列表，删除临时放行，复核管理口 ACL | 防火墙配置文件/规则集哈希、Windows Security `4946`/`4947`/`4950` 等规则变更事件、云 `AuthorizeSecurityGroupIngress`、网络设备 `configuration changed` 记录 |
| 安全代理停服与工具篡改 `T1685`/`T1688`/`T1689` | [T1685.html](上游原文/文档/T1685.html)：「stopping specific services, killing processes, modifying or deleting tool configuration files and Registry keys, or preventing tools from updating」；[T1689.html](上游原文/文档/T1689.html) 以 PowerShell 5+ 脚本块日志降级为例 | 按基线重装/重启代理、恢复服务启动类型与更新通道、撤销安全模式 BCD 项 | 服务控制管理器事件、进程启动/终止遥测、代理心跳缺口、配置哈希与版本清单、BCD 变更记录 |
| 备份与恢复 `T1490` | [T1490.html](上游原文/文档/T1490.html)：「delete or remove built-in data and turn off services designed to aid in the recovery ... such as a backup catalog, volume shadow copies, and automatic repair features」 | 从异地/离线不可变备份恢复目录与影子复制策略，核对恢复演练结果 | 备份作业删除/策略变更日志、离线副本完整性校验、恢复演练记录与 RPO/RTO 对照 |

> 表中恢复动作只写授权基线的恢复方向，不提供针对真实第三方部署的可执行削弱命令；任何日志清理或策略变更在演练前后都必须与基线快照逐项核对。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 审计策略与日志服务 | Windows Security `4719`、`1102`；EventLog 服务事件；Linux `auditctl`/`auditd` 单元变更与 `/var/log/audit/audit.log` 缺口 | 合规加固、日志轮转与计划维护同样改策略；须与变更单和基线哈希核对 |
| 防火墙规则 | Windows Security `4946`–`4954`；云审计 `AuthorizeSecurityGroupIngress`/`RevokeSecurityGroupIngress`；网络设备配置变更 | 正常发布与应急联通会临时加规则；按审批窗口与规则 TTL 收敛 |
| 代理心跳中断 | EDR/日志代理 `heartbeat`、`last_seen`、进程终止与服务状态 | 网络抖动、升级重启也会产生心跳缺口；用多点遥测与主机本地日志区分 |
| 备份/恢复设施 | 备份目录/作业删除事件、卷影副本状态、不可变存储策略变更 | 例行保留期清理会删除旧副本；与保留策略及离线副本校验比对 |
| 工具 UI 假象 `T1685.003` | 控制台状态与底层服务/进程实际状态不一致、证书与二进制哈希不符 | 缓存页面与采集延迟会产生「看似正常」；需独立采集端侧重核 |

**ATT&CK ID**：上表已逐项核对 v20.2 ID（`T1685.*`、`T1686.*`、`T1687`、`T1688`、`T1689`、`T1690`、`T1490`）；涉及具体产品与版本的行为映射 **写卡时核对**，不把战术归类当作告警结论。

## 4. 来源与许可

- **证据状态**：`静态摘录`。只摘录固定提交 STIX 对象与官方页面文本，未运行任何削弱、恢复或检测验证。
- **结构化来源**：MITRE ATT&CK `mitre-attack/attack-stix-data`，标签 `v20.2`，提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`，<https://github.com/mitre-attack/attack-stix-data>，取得时间 2026-12-24；`enterprise-attack/enterprise-attack.json` 因 55,674,127 字节（>5 MB）未复制，归档仅含 `ATT&CK-STIX/` 下的许可与说明文件，正文摘录均来自上述固定提交。
- **官方 HTML 页面**：<https://attack.mitre.org/>，取得时间 2026-12-24，逐页存于 [上游原文/文档/](上游原文/文档/)。归档说明见 [上游原文/README.md](上游原文/README.md)，哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。许可：MITRE ATT&CK 许可（[`ATT&CK-STIX/LICENSE.txt`](上游原文/ATT&CK-STIX/LICENSE.txt)），**独立归档，不并入自写 MIT 内容**。
- **本项目补写**：迁移对照表、非 EDR 控制削弱机制/恢复/审计证据表、检测观测清单为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于授权靶场与防御侧审计核对；v20.2 之后若 ATT&CK 再次调整技术编号，须按新提交重核，不沿用旧 `T1562.*` 作为新增映射。
