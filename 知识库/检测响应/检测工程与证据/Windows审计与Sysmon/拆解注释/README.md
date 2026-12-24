# Windows 审计与 Sysmon 配置/规则拆解注释

本目录对 `../上游原文/` 中选定的 4 组配置文件、基线脚本与检测规则做逐段中文拆解，行号均相对固定提交原文。

| 序号 | 拆解文件 | 对应上游原文 | 拆解重点 |
| --- | --- | --- | --- |
| 01 | [01-sysmon-modular-规则组与LSASS访问配置.md](01-sysmon-modular-规则组与LSASS访问配置.md) | `sysmon-modular/1_process_creation/include_disable_windows_auditing.xml`、`10_process_access/include_lsass_access.xml` | `RuleGroup` 组合逻辑、`OriginalFileName` 防改名匹配与 LSASS `GrantedAccess` 掩码 |
| 02 | [02-palantir-WEF订阅与XPath查询.md](02-palantir-WEF订阅与XPath查询.md) | `palantir-wef/wef-subscriptions/Process-Execution.xml` | WEF 订阅 XML、XPath `<Select>` 过滤边界与权限前提 |
| 03 | [03-Yamato-Windows日志扩容与auditpol-GUID基线.md](03-Yamato-Windows日志扩容与auditpol-GUID基线.md) | `EnableWindowsLogSettings/YamatoSecurityConfigureWinEventLogs.bat` | `wevtutil` 扩容、`auditpol` GUID 写法与 PowerShell 32/64 位注册表路径注意项 |
| 04 | [04-Sigma-LSASS进程访问跨源字段映射.md](04-Sigma-LSASS进程访问跨源字段映射.md) | `sigma/rules/windows/process_access/proc_access_win_lsass_memdump.yml` | Sigma `process_access` 字段与 Sysmon EID 10 的对应关系及误报治理 |

<!-- kb-navigation:start -->

- [01-sysmon-modular-规则组与LSASS访问配置.md](01-sysmon-modular-规则组与LSASS访问配置.md)
- [02-palantir-WEF订阅与XPath查询.md](02-palantir-WEF订阅与XPath查询.md)
- [03-Yamato-Windows日志扩容与auditpol-GUID基线.md](03-Yamato-Windows日志扩容与auditpol-GUID基线.md)
- [04-Sigma-LSASS进程访问跨源字段映射.md](04-Sigma-LSASS进程访问跨源字段映射.md)

<!-- kb-navigation:end -->
