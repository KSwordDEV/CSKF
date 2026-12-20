# 跨平台日志检测规则-SigmaHQ

- 上游：[SigmaHQ/sigma](https://github.com/SigmaHQ/sigma)
- 固定提交：`5ba74f214919cf937f1f1c37ea0044940913eca0`
- 提交日期：2026-12-19T13:27:58Z
- 该提交作者：Nimesh Upadhyay；各篇作者、贡献者与版权保留在上游原文及许可声明中。
- 取得时间：2026-12-20T09:28:23.138197+00:00
- 许可：规则 DRL-1.1；上游 LICENSE 分别说明规则、规范和标志

## 选定范围

完整取得固定提交中选定的 Windows Security/Sysmon、Linux auditd 和 AWS 规则子目录；逐篇排除不收主题。规则中的日志源、字段、误报、作者和日期保持原样。

原文字节未改写；本页、文件清单和校验清单为归档补写。提交作者不是全部正文的唯一作者。
这里是离线参考材料：未执行所存源码、命令、检测规则或查询，未读取本机真实日志，未探测任何外部目标。

按日志源、事件编号或具体问题选择正文。规则命中不等于事件已确认；适用版本、日志前提、误报和处置影响以各篇原文为准。

## 本地入口

- [逐文件来源、类型和大小](文件清单.md)
- [SHA-256 校验清单](SHA256SUMS.txt)

- [CONTRIBUTING.md](原文/CONTRIBUTING.md)
- [LICENSE](原文/LICENSE)
- [README.md](原文/README.md)

## 实收统计

| 类型 | 文件数 | 字节 |
| --- | ---: | ---: |
| 说明正文 | 2 | 18892 |
| 许可与署名 | 1 | 384 |
| 图件 | 2 | 924012 |
| 规则查询配置 | 251 | 307094 |

## 未取得或排除

- `rules/windows/builtin/security/win_security_alert_enable_weak_encryption.yml`：路径主题或单文件大小不在收录范围。
- `rules/windows/builtin/security/win_security_dpapi_domain_backupkey_extraction.yml`：路径主题或单文件大小不在收录范围。
- `rules/windows/builtin/security/win_security_dpapi_domain_masterkey_backup_attempt.yml`：路径主题或单文件大小不在收录范围。
- `rules/windows/builtin/security/win_security_kerberoasting_activity.yml`：路径主题或单文件大小不在收录范围。
- `rules/windows/builtin/security/win_security_kerberos_asrep_roasting.yml`：路径主题或单文件大小不在收录范围。
- `rules/windows/builtin/security/win_security_syskey_registry_access.yml`：路径主题或单文件大小不在收录范围。

## DRL 许可全文

上游根 LICENSE 指向的 [DRL-1.1 原始许可及取得说明](许可补充/README.md) 已保存。再分发时同时保留许可、原始作者字段及来源；使用规则产生告警时也须注意原许可对作者归属的条件。

<!-- kb-navigation:start -->

- [原文/](原文/README.md)
- [许可补充/](许可补充/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [文件清单.md](文件清单.md)
- [迁移前-SHA256SUMS.txt](迁移前-SHA256SUMS.txt)

<!-- kb-navigation:end -->
