# 上游原文：GTFOBins、linux-exploit-suggester 与 PEASS-ng / linPEAS

本目录保存与 Linux 提权枚举、SUID/SGID/能力位/定时任务/容器逃逸面/内核 CVE 匹配直接相关的三个公开仓库的选定文件，原文未改写、未翻译，保留各上游 `LICENSE`。取得日期 2026-12-20（临时克隆此前已下载，见 [来源说明](../../../../参考资料/来源说明/红队与对抗/Linux提权.md)）。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。全部内容仅静态保存与阅读，未执行其中任何脚本、命令或检测规则。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件 |
| --- | --- | --- | --- | --- |
| `gtfobins/` | <https://github.com/GTFOBins/GTFOBins.github.io> | `acd524623f9c406acedd2754ebd9c2431f3675ad` | GPL-3.0（`LICENSE`，GPLv3 全文 35149 字节） | `LICENSE`、`README.md`、`scope.md`、`api.json`、`mitre.json`，以及 `_gtfobins/` 下全部 478 个程序条目（每程序一个无扩展名 YAML，含 `functions` 与 `contexts`），共 483 个文件 |
| `les/` | <https://github.com/mzet-/linux-exploit-suggester> | `ac83741d8fd315ad5b3aae0cb3c32a715edee76a` | GPL-3.0（`LICENSE`，GPLv3 全文 35141 字节；脚本头 4-10 行声明 GPL） | `LICENSE`、`README.md`、`CHANGELOG`、`linux-exploit-suggester.sh`（`VERSION=v1.2`，2771 行），共 4 个文件 |
| `peass/` | <https://github.com/peass-ng/PEASS-ng> | `4de11b0bfd5fb1d58834172aa95afd2843d3b286` | GPL（`LICENSE`：COPYING 声明并附 GNU General Public License 全文，Copyright 2019-2024 Carlos Polop Martin；各脚本头标 `License: GNU GPL`） | `LICENSE`、`linPEAS/README.md`，以及 `linPEAS/builder/linpeas_parts/` 下 34 个选定脚本（见下表），共 36 个文件 |

`peass/linPEAS/builder/linpeas_parts/` 选取清单（34 个）：

- `1_system_information/`：`2_Sudo_version.sh`、`4_Path.sh`、`10_Environment.sh`、`19_Kernel_Exploit_Registry.sh`
- `8_interesting_perms_files/`：`1_SUID.sh`、`2_SGID.sh`、`3_Files_ACLs.sh`、`4_Capabilities.sh`、`5_Users_with_capabilities.sh`、`6_Misconfigured_ldso.sh`、`7_Files_etc_profile_d.sh`、`8_Files_etc_init_d.sh`
- `4_procs_crons_timers_srvcs_sockets/`：`7_Cron_jobs.sh`、`9_System_timers.sh`、`10_Services.sh`、`11_Systemd.sh`
- `6_users_information/`：`7_Sudo_l.sh`、`8_Sudo_tokens.sh`、`10_Pkexec.sh`、`11_Superusers.sh`
- `2_container/`：`3_Container_details.sh`、`5_Container_breakout.sh`、`6_Kubernetes_surfaces.sh`
- `functions/`：`kernel_cve_registry_checks.sh`、`checkSystemdWritableDropins.sh`、`checkSystemdWritableExecPaths.sh`、`checkGlibcTunablesCVE20234911.sh`、`checkProcSysBreakouts.sh`、`checkContainerExploits.sh`、`checkRootWritableProcessPaths.sh`
- `variables/`：`kernel_cve_registry_data.sh`、`kernel.sh`、`sidG.sh`、`capsVB.sh`

## 许可说明

- `gtfobins/`：GPL-3.0。GTFOBins 站点内容为该仓库的构建输入，本库原样保留 GPLv3 全文与其 `README.md`/`scope.md` 声明。
- `les/`：GPL-3.0。脚本头部声明"comes with ABSOLUTELY NO WARRANTY … under the terms of the GNU General Public License. See LICENSE"。
- `peass/`：GPL。`LICENSE` 为 GNU General Public License 全文与 peass-ng 版权声明；各 `linpeas_parts` 脚本头部另有 `# License: GNU GPL` 注释与作者信息。
- 三者均为 GPL 系列许可，本库仅作静态学习归档，原文之间不合并、不改写。知识库新增的中文说明与整理结构按项目约定采用 MIT；原始文本的权利声明与许可不变。
- 归档的脚本是公开的枚举/检查/匹配逻辑，本库不运行它们，也不据此对任何主机执行枚举、利用或提权操作。

## 未复制的相关仓库

| 仓库 | 未复制原因 | 库内处理 |
| --- | --- | --- |
| `peass-ng/PEASS-ng` 的其余部分（`winPEAS/`、`macPEAS/`、`linPEAS/builder/linpeas_parts/` 中未列出的脚本、`linPEAS/tests/`、`linPEAS/builder/src/`、`images/`） | 与 Linux 提权主题无直接关系或为构建/测试代码；测试断言与生成器不是本专题讨论对象 | 仅在来源说明登记，不复制 |
| `gtfobins/` 的站点模板与页面生成器（`_layouts/`、`_includes/`、`Gemfile` 等） | 只保留数据条目与说明文件，页面模板不承载枚举数据 | 不复制 |
| `linux-exploit-suggester` 的 `.github/`、截图与发布物 | 与脚本逻辑无关 | 不复制 |

## 排除范围

- `gtfobins/_gtfobins/` 只取 YAML 条目本体（无 `.yaml` 扩展名），未做任何格式转换；缺失的 478 个条目中未逐一人工核对内容，正文仅引用已核对过的条目（`sudo`、`find`、`cp`、`bash`、`python`、`env`、`pkexec`、`tar`、`docker`）。
- `les/` 只取主脚本、`README.md`、`CHANGELOG`、`LICENSE`；未取仓库页面、issue 模板。
- `peass/` 只取上述 34 个 `linpeas_parts` 脚本与 `linPEAS/README.md`；`linPEAS/builder/linpeas_parts/` 中其它脚本、`linPEAS/builder/linpeas_builder.py`、`linPEAS/tests/` 与生成后的 `linpeas.sh` 未保存。
- 所有仓库的 `.git`、二进制产物、图片均未保存。

## 取得与校验

- 取得方式：`git clone --depth 1 --filter=blob:none --sparse https://github.com/<org>/<repo>`（代理 `http://127.0.0.1:17897`），提交号由 `git rev-parse HEAD` 得到；未携带 Git 历史。
- 校验：`SHA256SUMS.txt` 以 `hash  ./相对路径` 格式列出 523 个文件（相对本目录）。生成后用 Python `hashlib.sha256` 逐文件复验，523 条全部一致（BAD=0）。Windows 环境无 `sha256sum` 命令，未运行 `sha256sum -c`；在类 Unix 环境可用 `sha256sum -c SHA256SUMS.txt` 复验同一清单。
- 体量：523 个上游文件合计 982,921 字节；含 `SHA256SUMS.txt` 与 `README.md` 共 524 个文件、约 1.03 MB；单文件最大 `peass/linPEAS/builder/linpeas_parts/6_users_information/7_Sudo_l.sh`（169,993 字节），均小于 5 MB。
- 状态：仅静态保存与阅读，未执行 `linux-exploit-suggester.sh`、任何 `linpeas_parts` 脚本或 GTFOBins 条目中的命令。

## 与注释的对应

| 上游文件 | 库内注释 |
| --- | --- |
| `gtfobins/_gtfobins/{sudo,find,cp,bash,python,env,pkexec,tar,docker}` | [拆解注释/GTFOBins条目结构与SUID上下文注释.md](../拆解注释/GTFOBins条目结构与SUID上下文注释.md) |
| `peass/linPEAS/builder/linpeas_parts/8_interesting_perms_files/{1_SUID.sh,2_SGID.sh,4_Capabilities.sh}` | [拆解注释/linPEAS-SUID与能力位枚举注释.md](../拆解注释/linPEAS-SUID与能力位枚举注释.md) |
| `peass/linPEAS/builder/linpeas_parts/6_users_information/{7_Sudo_l.sh,8_Sudo_tokens.sh}`、`1_system_information/2_Sudo_version.sh` | [拆解注释/linPEAS-sudo配置与版本检查注释.md](../拆解注释/linPEAS-sudo配置与版本检查注释.md) |
| `peass/linPEAS/builder/linpeas_parts/4_procs_crons_timers_srvcs_sockets/{7_Cron_jobs.sh,11_Systemd.sh}`、`8_interesting_perms_files/6_Misconfigured_ldso.sh` | [拆解注释/linPEAS-定时任务与ldso配置注释.md](../拆解注释/linPEAS-定时任务与ldso配置注释.md) |
| `les/linux-exploit-suggester.sh`、`peass/.../functions/kernel_cve_registry_checks.sh`、`variables/kernel_cve_registry_data.sh` | [拆解注释/漏洞建议器匹配逻辑注释.md](../拆解注释/漏洞建议器匹配逻辑注释.md) |

<!-- kb-navigation:start -->

- [gtfobins/](gtfobins/README.md)
- [les/](les/README.md)
- [peass/](peass/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
