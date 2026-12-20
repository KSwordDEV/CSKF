# Windows取证痕迹手册-Psmths

- 上游：[Psmths/windows-forensic-artifacts](https://github.com/Psmths/windows-forensic-artifacts)
- 固定提交：`b5d40793519053ea4b1a7b47fd68e7a44aa4b984`
- 提交日期：2026-11-02T17:26:51Z
- 该提交作者：Psmth；各篇作者、贡献者与版权保留在上游原文及许可声明中。
- 取得时间：2026-12-20T09:28:23.138197+00:00
- 许可：MIT

## 选定范围

账户、浏览器、主机枚举、执行、文件、组策略、网络和用户活动取证解释与原图。不取持久化实施方向和 SAM hive 篇。

原文字节未改写；本页、文件清单和校验清单为归档补写。提交作者不是全部正文的唯一作者。
这里是离线参考材料：未执行所存源码、命令、检测规则或查询，未读取本机真实日志，未探测任何外部目标。

按日志源、事件编号或具体问题选择正文。规则命中不等于事件已确认；适用版本、日志前提、误报和处置影响以各篇原文为准。

## 本地入口

- [逐文件来源、类型和大小](文件清单.md)
- [SHA-256 校验清单](SHA256SUMS.txt)

- [LICENSE](原文/LICENSE)
- [README.md](原文/README.md)
- [account/evtx-4624-successful-logon.md](原文/account/evtx-4624-successful-logon.md)
- [account/evtx-4625-failed-logon.md](原文/account/evtx-4625-failed-logon.md)
- [account/evtx-4648-explicit-credentials.md](原文/account/evtx-4648-explicit-credentials.md)
- [account/evtx-4720-account-created.md](原文/account/evtx-4720-account-created.md)
- [account/group-membership-key.md](原文/account/group-membership-key.md)
- [account/profile-list-key.md](原文/account/profile-list-key.md)
- [browser/firefox-places-sqlite.md](原文/browser/firefox-places-sqlite.md)
- [enumeration/computer-name.md](原文/enumeration/computer-name.md)
- [enumeration/current-version.md](原文/enumeration/current-version.md)
- [enumeration/interfaces.md](原文/enumeration/interfaces.md)
- [enumeration/network-cards.md](原文/enumeration/network-cards.md)
- [enumeration/select.md](原文/enumeration/select.md)
- [enumeration/time-zone-information.md](原文/enumeration/time-zone-information.md)
- [execution/amcache.md](原文/execution/amcache.md)
- [execution/bam-dam.md](原文/execution/bam-dam.md)
- [execution/evtx-4104-script-block-logging.md](原文/execution/evtx-4104-script-block-logging.md)
- [execution/evtx-4688-process-created.md](原文/execution/evtx-4688-process-created.md)
- [execution/evtx-9707-shell-core.md](原文/execution/evtx-9707-shell-core.md)
- [execution/prefetch.md](原文/execution/prefetch.md)
- [execution/program-compatibility-assistant.md](原文/execution/program-compatibility-assistant.md)
- [execution/shimcache.md](原文/execution/shimcache.md)
- [execution/srum-db.md](原文/execution/srum-db.md)
- [execution/wer-files.md](原文/execution/wer-files.md)
- [file-activity/automatic-destinations.md](原文/file-activity/automatic-destinations.md)
- [file-activity/detectionhistory.md](原文/file-activity/detectionhistory.md)
- [file-activity/mft.md](原文/file-activity/mft.md)
- [file-activity/recycle-bin-files.md](原文/file-activity/recycle-bin-files.md)
- [file-activity/trustrecords-registry-key.md](原文/file-activity/trustrecords-registry-key.md)
- [file-activity/usn-journal.md](原文/file-activity/usn-journal.md)
- [file-activity/zone-identifier.md](原文/file-activity/zone-identifier.md)
- [group-policy/evtx-1502-computer-gpo-success.md](原文/group-policy/evtx-1502-computer-gpo-success.md)
- [group-policy/evtx-1503-user-gpo-success.md](原文/group-policy/evtx-1503-user-gpo-success.md)
- [group-policy/evtx-4000-computer-boot-gpo-processing-start.md](原文/group-policy/evtx-4000-computer-boot-gpo-processing-start.md)
- [group-policy/evtx-4001-user-logon-gpo-processing-start.md](原文/group-policy/evtx-4001-user-logon-gpo-processing-start.md)
- [group-policy/evtx-4004-computer-manual-gpo-processing-start.md](原文/group-policy/evtx-4004-computer-manual-gpo-processing-start.md)
- [group-policy/evtx-4005-user-manual-gpo-processing-start.md](原文/group-policy/evtx-4005-user-manual-gpo-processing-start.md)
- [group-policy/evtx-5312-list-of-gpo.md](原文/group-policy/evtx-5312-list-of-gpo.md)
- [network/evtx-1024-rdp-activex.md](原文/network/evtx-1024-rdp-activex.md)
- [network/evtx-2004-firewall.md](原文/network/evtx-2004-firewall.md)
- [network/evtx-2005-firewall.md](原文/network/evtx-2005-firewall.md)
- [network/evtx-2006-firewall.md](原文/network/evtx-2006-firewall.md)
- [network/evtx-2052-firewall-windows-11.md](原文/network/evtx-2052-firewall-windows-11.md)
- [network/evtx-2071-firewall-windows-11.md](原文/network/evtx-2071-firewall-windows-11.md)
- [network/evtx-2073-firewall-windows-11.md](原文/network/evtx-2073-firewall-windows-11.md)
- [network/evtx-4778-session-reconnected.md](原文/network/evtx-4778-session-reconnected.md)
- [network/evtx-5156-wfp-permitted.md](原文/network/evtx-5156-wfp-permitted.md)
- [network/evtx-8001-wlan-connect.md](原文/network/evtx-8001-wlan-connect.md)
- [network/evtx-8003-wlan-disconnect.md](原文/network/evtx-8003-wlan-disconnect.md)
- [network/rdp-bitmap-cache.md](原文/network/rdp-bitmap-cache.md)
- [network/terminal-server-client-keys.md](原文/network/terminal-server-client-keys.md)
- [network/terminal-services-local-21.md](原文/network/terminal-services-local-21.md)
- [network/terminal-services-local-24.md](原文/network/terminal-services-local-24.md)
- [network/terminal-services-remote-1149.md](原文/network/terminal-services-remote-1149.md)
- [network/tracing-keys.md](原文/network/tracing-keys.md)
- [user-activity/winget.md](原文/user-activity/winget.md)
- [user-activity/wordwheelquery.md](原文/user-activity/wordwheelquery.md)

## 实收统计

| 类型 | 文件数 | 字节 |
| --- | ---: | ---: |
| 许可与署名 | 1 | 1062 |
| 说明正文 | 57 | 248319 |
| 图件 | 2 | 56933 |

## 未取得或排除

选定范围内本批无取得失败。范围外的路径未下载，不代表整库归档。

## 仓库根路径图件的本地入口

上游使用 `/media/...` 根路径，本地直接读原文时不会自动改成相对路径；原文未改写，下面直接提供本地图件。

- [README.md 引用的 media/title-2.png](原文/media/title-2.png)。
- [execution/srum-db.md 引用的 media/examples/srum_dump_output.png](原文/media/examples/srum_dump_output.png)。

这些原图展示指南标题或 SRUM 解析结果例子；解析结果截图用于对照字段，不替代正文中的判断条件，也不是本机采集。

<!-- kb-navigation:start -->

- [原文/](原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [文件清单.md](文件清单.md)
- [迁移前-SHA256SUMS.txt](迁移前-SHA256SUMS.txt)

<!-- kb-navigation:end -->
