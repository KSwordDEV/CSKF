# Linux 提权

本专题整理 Linux 本地提权的常见提权面：SUID/SGID、文件能力位（file capabilities）、sudo 配置与其中的经典漏洞、cron/systemd 定时任务、PATH 与 ld.so 预加载、可写文件与服务、内核漏洞与漏洞建议器的匹配逻辑、以及容器环境里的常见提权面。材料以上游原文（GTFOBins、linux-exploit-suggester、PEASS-ng/linPEAS）的静态阅读为基础，并在 [机制与源码拆解.md](机制与源码拆解.md) 中逐段引用与注释。

内容全部来自公开文档与开源仓库的静态阅读：没有编译或运行任何提权工具，没有在目标主机上执行任何命令。文中的命令与利用片段只用于说明机制与检测对应，未经验证。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（约 6400 汉字）：13 节，按提权面逐节拆解机制、引用上游源码/数据的行号并做中文注释，含检测视角与出处 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇拆解注释的对应表（每篇绑定哪些上游文件） |
| [拆解注释/GTFOBins条目结构与SUID上下文注释.md](拆解注释/GTFOBins条目结构与SUID上下文注释.md) | GTFOBins 的 YAML 结构、`contexts` 键、`sudo`/`find`/`cp`/`python`/`bash`/`tar`/`env`/`pkexec`/`docker` 条目注释 |
| [拆解注释/linPEAS-SUID与能力位枚举注释.md](拆解注释/linPEAS-SUID与能力位枚举注释.md) | linPEAS 的 SUID/SGID 枚举、可写/未知二进制、依赖与 RPATH、pinns/ndsudo、能力位与 `capsVB`、binfmt_misc 线索 |
| [拆解注释/linPEAS-sudo配置与版本检查注释.md](拆解注释/linPEAS-sudo配置与版本检查注释.md) | linPEAS 的 sudo 版本检查（CVE-2025-32462/32463）、`sudo -l` 取法、`env_keep` 与可写脚本、sudo 令牌与 `ptrace_scope`、pkexec |
| [拆解注释/linPEAS-定时任务与ldso配置注释.md](拆解注释/linPEAS-定时任务与ldso配置注释.md) | linPEAS 的 cron 清单与被动探针、chkrootkit 静态匹配、systemd `EnvironmentFile`/PATH、ld.so 配置与预加载、PATH 染色 |
| [拆解注释/漏洞建议器匹配逻辑注释.md](拆解注释/漏洞建议器匹配逻辑注释.md) | linux-exploit-suggester 的 heredoc 记录、`Reqs` 解析、版本比较、主循环；linPEAS 内核 CVE 数据集与 `kercve_ver_cmp` |
| [检测映射.md](检测映射.md) | 观测层次总表、按提权面的判据（auditd、sudo/faillog 日志、`su` 与 passwd 审计、eBPF、文件完整性）、Sigma/YARA/Suricata 方向、盲区表、静态验证方法、库内检测目录 |
| [上游原文/README.md](上游原文/README.md) | 上游仓库、固定提交、许可、选取范围、排除范围、校验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 523 个上游文件的 SHA-256 清单（相对 `上游原文/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Linux提权.md) | 来源清单、取得方式、许可与分发边界、校验结果、缺口 |

## 建议阅读顺序

1. 本页（了解范围与证据状态）。
2. [机制与源码拆解.md](机制与源码拆解.md) §1–§4（权限边界、SUID/SGID 与 GTFOBins、能力位、sudo 与 CVE-2021-3156/4034）。
3. 对应拆解注释：[GTFOBins 条目注释](拆解注释/GTFOBins条目结构与SUID上下文注释.md)、[SUID 与能力位枚举注释](拆解注释/linPEAS-SUID与能力位枚举注释.md)、[sudo 配置与版本检查注释](拆解注释/linPEAS-sudo配置与版本检查注释.md)。
4. [机制与源码拆解.md](机制与源码拆解.md) §5–§9（cron/systemd、PATH 与 ld.so、可写文件与服务、内核漏洞与建议器、容器）。
5. 对应拆解注释：[定时任务与 ld.so 注释](拆解注释/linPEAS-定时任务与ldso配置注释.md)、[漏洞建议器匹配逻辑注释](拆解注释/漏洞建议器匹配逻辑注释.md)。
6. [检测映射.md](检测映射.md)（把机制落成观测点与规则方向），再回看 [上游原文/README.md](上游原文/README.md) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/Linux提权.md)。

## 证据状态

- **静态来源**：机制描述来自公开文档（ATT&CK、GitHub 仓库、漏洞分析文章）与上游原文的静态阅读；引用处以 `上游原文/...:行号` 标注。
- **源码分析**：所有"脚本如何判定"的结论来自对上游 `.sh`/YAML 文本的逐行阅读，未运行脚本；脚本自身的"候选/线索"与"结论"在原文注释里有明确区分。
- **本机实测**：无。没有在 Linux 主机或容器中验证任何判据、规则或利用；[检测映射.md](检测映射.md) §5 列出了可做的静态验证步骤。
- **测试断言**：无。未执行任何单元测试或复现实验；上游仓库自带的测试（PEASS-ng 的 `linPEAS/tests`）未纳入本专题。
- **未源码核验的事实**：CVE-2021-3156（Baron Samedit）与 CVE-2021-4034（PwnKit）的机理概述基于公开分析文章，本专题没有复制其利用代码，也没有独立复核其细节；[机制与源码拆解.md](机制与源码拆解.md) §4.3、§4.4 已标明为"机理概述"。
- **时效**：上游固定提交的日期为 2026-05-27（GTFOBins）、2026-11-17（linux-exploit-suggester）、2026-12-16（PEASS-ng）；之后的上游变化未纳入。

## 来源与许可摘要

| 上游 | 固定提交 | 许可 | 取得日期 | 选取范围 |
| --- | --- | --- | --- | --- |
| [GTFOBins/GTFOBins.github.io](https://github.com/GTFOBins/GTFOBins.github.io) | `acd524623f9c406acedd2754ebd9c2431f3675ad` | GPL-3.0（`上游原文/gtfobins/LICENSE`） | 2026-12-20 | `_gtfobins/` 全部 478 个条目、`README.md`、`scope.md`、`api.json`、`mitre.json`、`LICENSE` |
| [mzet-/linux-exploit-suggester](https://github.com/mzet-/linux-exploit-suggester) | `ac83741d8fd315ad5b3aae0cb3c32a715edee76a` | GPL-3.0（`上游原文/les/LICENSE`） | 2026-12-20 | `linux-exploit-suggester.sh`（`VERSION=v1.2`）、`README.md`、`CHANGELOG`、`LICENSE` |
| [peass-ng/PEASS-ng](https://github.com/peass-ng/PEASS-ng) | `4de11b0bfd5fb1d58834172aa95afd2843d3b286` | GPL-3.0（`上游原文/peass/LICENSE`） | 2026-12-20 | `linPEAS/README.md` 与 `linPEAS/builder/linpeas_parts/` 下 34 个相关脚本/变量文件（清单见 [上游原文/README.md](上游原文/README.md)）、`LICENSE` |

- 逐文件 SHA-256 与文件数、字节数见 [上游原文/README.md](上游原文/README.md)。
- 未复制全文的来源（仅登记）见 [来源说明](../../../参考资料/来源说明/红队与对抗/Linux提权.md) 第二节。
- 更完整的来源、选取与排除说明见 [上游原文/README.md](上游原文/README.md) 和 [来源说明](../../../参考资料/来源说明/红队与对抗/Linux提权.md)；本专题补写文字按项目约定采用 MIT；上游原文保持原样，未改动。

## 相邻目录

- 上级导航：[Linux 方向总目录](../../README.md)（原标签“红队与对抗”有误，该路径实际指向 `知识库/Linux/README.md`，R-AUDIT-64 更正）；本专题所属目录：[Linux与内核攻防](../README.md)。
- 同级专题：[Linux 进程注入与内存执行](../Linux进程注入与内存执行/README.md)。
- 检测专题：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)。
- 检测规则入口：[检测响应](../../../检测响应/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)。
- 主机观测与日志：[审计日志](../../../检测响应/审计日志/README.md)、[主机观测](../../../检测响应/主机观测/README.md)、[osquery 主机查询](../../../检测响应/osquery主机查询/README.md)、[容器运行时检测](../../../检测响应/容器运行时检测/README.md)。
- 来源说明目录：[参考资料/来源说明/红队与对抗](../../../参考资料/来源说明/红队与对抗/Linux提权.md)。

## 出处

- GTFOBins：<https://github.com/GTFOBins/GTFOBins.github.io>，提交 `acd524623f9c406acedd2754ebd9c2431f3675ad`，GPL-3.0，取得日期 2026-12-20。
- linux-exploit-suggester：<https://github.com/mzet-/linux-exploit-suggester>，提交 `ac83741d8fd315ad5b3aae0cb3c32a715edee76a`，GPL-3.0，`VERSION=v1.2`，取得日期 2026-12-20。
- PEASS-ng（linPEAS）：<https://github.com/peass-ng/PEASS-ng>，提交 `4de11b0bfd5fb1d58834172aa95afd2843d3b286`，GPL-3.0，取得日期 2026-12-20。
- 适用条件：Linux 本地提权面，静态阅读；不构成任何主机上的可利用性结论。
- 本专题补写文字按项目约定采用 MIT；上游原文保持其原有许可（见各 `上游原文/<仓库>/LICENSE`）。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
