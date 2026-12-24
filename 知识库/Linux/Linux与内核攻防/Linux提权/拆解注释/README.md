# 拆解注释：对应表

本目录是 [机制与源码拆解.md](../机制与源码拆解.md) 的配套逐行注释。每篇只做静态注释，代码块为上游原文节选（标题标出源行范围），块外为中文补写；完整原文以 [上游原文](../上游原文/README.md) 为准。未运行任何上游脚本。

| 篇目 | 绑定的上游原文（路径相对 `上游原文/`） | 对应机制文章节 |
| --- | --- | --- |
| [GTFOBins条目结构与SUID上下文注释.md](GTFOBins条目结构与SUID上下文注释.md) | `gtfobins/_gtfobins/` 下 `sudo`、`find`、`cp`、`python`、`bash`、`tar`、`env`、`pkexec`、`docker`；`gtfobins/scope.md`、`api.json`、`mitre.json` | §2.2、§2.1 |
| [linPEAS-SUID与能力位枚举注释.md](linPEAS-SUID与能力位枚举注释.md) | `peass/linPEAS/builder/linpeas_parts/8_interesting_perms_files/1_SUID.sh`、`2_SGID.sh`、`4_Capabilities.sh`；`variables/sidG.sh`、`variables/capsVB.sh` | §2.3、§3.2 |
| [linPEAS-sudo配置与版本检查注释.md](linPEAS-sudo配置与版本检查注释.md) | `peass/.../1_system_information/2_Sudo_version.sh`；`6_users_information/7_Sudo_l.sh`、`8_Sudo_tokens.sh`、`10_Pkexec.sh` | §4.1、§4.2 |
| [linPEAS-定时任务与ldso配置注释.md](linPEAS-定时任务与ldso配置注释.md) | `peass/.../4_procs_crons_timers_srvcs_sockets/7_Cron_jobs.sh`、`11_Systemd.sh`；`8_interesting_perms_files/6_Misconfigured_ldso.sh`；`1_system_information/4_Path.sh` | §5.2、§5.3、§6.1、§6.2 |
| [漏洞建议器匹配逻辑注释.md](漏洞建议器匹配逻辑注释.md) | `les/linux-exploit-suggester.sh`；`peass/.../variables/kernel_cve_registry_data.sh`；`peass/.../functions/kernel_cve_registry_checks.sh` | §8.2、§8.3 |

- 每篇结尾的"文末出处"给出上游提交、许可与取得日期（2026-12-20）。
- 本目录文字按项目约定采用 MIT；上游原文保持原有许可。
- 来源与许可边界见 [来源说明](../../../../参考资料/来源说明/红队与对抗/Linux提权.md)。

<!-- kb-navigation:start -->

- [GTFOBins条目结构与SUID上下文注释.md](GTFOBins条目结构与SUID上下文注释.md)
- [linPEAS-SUID与能力位枚举注释.md](linPEAS-SUID与能力位枚举注释.md)
- [linPEAS-sudo配置与版本检查注释.md](linPEAS-sudo配置与版本检查注释.md)
- [linPEAS-定时任务与ldso配置注释.md](linPEAS-定时任务与ldso配置注释.md)
- [漏洞建议器匹配逻辑注释.md](漏洞建议器匹配逻辑注释.md)

<!-- kb-navigation:end -->
