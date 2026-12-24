# Windows 审计与 Sysmon 事件拆解

本专题系统梳理 Windows 安全事件日志（Security/System/PowerShell Operational）与 Sysmon（v15.31 / schema 4.90）的核心事件 ID、关键字段、策略前置条件、XML 规则求值语义、WEF/WEC 采集链以及常见的日志丢失与规避盲区。

全部内容来自固定提交上游配置/脚本/规则（`olafhartong/sysmon-modular`、`palantir/windows-event-forwarding`、`Yamato-Security/EnableWindowsLogSettings`、`SigmaHQ/sigma`）与 Microsoft Learn 官方文档的静态阅读，未在本机修改审计策略、安装 Sysmon 或采集实机事件日志。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：高级审计策略与 `SCENoApplyLegacyAuditPolicy` 冲突、核心 Security/PowerShell 事件字段、Sysmon 架构与 EID 1–29/255 拆解、XML Schema 求值语义、采集链与日志丢失/规避面 |
| [拆解注释/README.md](拆解注释/README.md) | 4 篇配置、脚本与规则拆解对应表 |
| [拆解注释/01-sysmon-modular-规则组与LSASS访问配置.md](拆解注释/01-sysmon-modular-规则组与LSASS访问配置.md) | `include_disable_windows_auditing.xml` 与 `include_lsass_access.xml` 的 `RuleGroup`、`onmatch` 与 `GrantedAccess` 掩码拆解 |
| [拆解注释/02-palantir-WEF订阅与XPath查询.md](拆解注释/02-palantir-WEF订阅与XPath查询.md) | `Process-Execution.xml` 等 Source-Initiated WEF 订阅的 XPath 过滤边界与权限前提 |
| [拆解注释/03-Yamato-Windows日志扩容与auditpol-GUID基线.md](拆解注释/03-Yamato-Windows日志扩容与auditpol-GUID基线.md) | `YamatoSecurityConfigureWinEventLogs.bat` 中日志扩容、GUID 子类别启用及 32/64 位注册表路径注意项 |
| [拆解注释/04-Sigma-LSASS进程访问跨源字段映射.md](拆解注释/04-Sigma-LSASS进程访问跨源字段映射.md) | `proc_access_win_lsass_memdump.yml` 中 `TargetImage`、`GrantedAccess` 与 `CallTrace` 字段语义及信噪比取舍 |
| [检测映射.md](检测映射.md) | Security Log vs Sysmon vs PowerShell/ETW 行为域对照矩阵、采集健康/篡改告警、盲区与离线核验清单 |
| [上游原文/README.md](上游原文/README.md) | 4 个上游仓库的地址、固定提交、许可、文件范围与校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 13 个归档上游文件的 SHA-256 清单 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Windows审计与Sysmon.md) | 已归档来源、仅登记未复制资料（含 `SwiftOnSecurity/sysmon-config` 无许可说明）、校验结果与未执行声明 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md)，建立 Windows 高级审计策略与 Sysmon 互补采集的全局视角。
2. 对照 `拆解注释/` 中 4 篇配置与规则拆解，理解 `RuleGroup`、`onmatch` 优先级、WEF XPath 与 `auditpol` GUID 的工程细节与常见坑点。
3. 最后读 [检测映射.md](检测映射.md)，结合库内已有 [Windows 审计证据](../../Windows审计证据/官方事件与策略/README.md)、[Sysmon 日志采集](../../Sysmon日志采集/README.md) 与 [Windows 事件转发](../../Windows事件转发/README.md) 核对完整采集基线。

## 证据状态

- 静态来源：`olafhartong/sysmon-modular`（`a45dedb13a43c0d8ea1fc6b580a0ac396fa74457`）、`palantir/windows-event-forwarding`（`c2b76fc16488afada5573cadf30de6376be51c2c`）、`Yamato-Security/EnableWindowsLogSettings`（`6d2c0a15351650309d9bb325d63c5ef051a2157d`）、`SigmaHQ/sigma`（`5ba74f214919cf937f1f1c37ea0044940913eca0`）共 13 个上游原文文件，SHA-256 全部核验一致。
- 本机实测：无。未修改本机审计策略或运行批处理脚本，未采集实机 EVTX。

## 相邻目录

- 库内既有检测工程：[Windows 审计证据](../../Windows审计证据/官方事件与策略/README.md)、[Sysmon 日志采集](../../Sysmon日志采集/README.md)、[Windows 事件转发](../../Windows事件转发/README.md)、[Sigma 规则](../../Sigma规则/README.md)
- 相邻机制专题：[ETW 架构与绕过](../../终端检测机制深挖/ETW架构与绕过/README.md)、[内核回调与驱动检测](../../终端检测机制深挖/内核回调与驱动检测/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
