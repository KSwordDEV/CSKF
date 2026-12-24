# 上游原文：peass-ng/PEASS-ng（linPEAS 主机枚举脚本）

本目录保存 Linux 主机枚举（sudo/capability/SUID/定时任务/systemd 服务与定时器）的公开检查脚本原文，原文未改写、未翻译，保留上游 `LICENSE`。取得日期 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。仅静态保存与阅读，未执行任何脚本或枚举命令。

## 来源

| 项目 | 来源 URL | 固定提交 | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `PEASS-ng/` | <https://github.com/carlospolop/PEASS-ng> | `1fc8b8f8164370deef779753893c129f5458eac4` | GPL-2.0-or-later（`LICENSE`：COPYING 声明并附 GNU GPL 全文，Copyright 2019-2024 Carlos Polop Martin） | `LICENSE` 与 `linPEAS/builder/linpeas_parts/` 下 6 个枚举脚本 |

选取文件：

- `1_system_information/2_Sudo_version.sh`：sudo 版本与已知缺陷版本对照（含 `sudo -V` 与包管理器版本线索）。
- `4_procs_crons_timers_srvcs_sockets/7_Cron_jobs.sh`：`/etc/crontab`、`/etc/cron.*`、`/var/spool/cron/` 与用户 cron 任务枚举。
- `4_procs_crons_timers_srvcs_sockets/11_Systemd.sh`：systemd 服务单元、定时器与可执行路径权限检查。
- `6_users_information/7_Sudo_l.sh`：`sudo -l -n` 及各用户可用 sudo 规则展开（含大体积规则展开逻辑）。
- `8_interesting_perms_files/4_Capabilities.sh`：进程 `/proc/<pid>/status` 与文件 capability（`capsh --decode`）枚举，含 `CapEff` 高亮与 MITRE 标注。
- `8_interesting_perms_files/1_SUID.sh`：SUID/SGID 可执行文件与 GTFOBins 对照线索。

## 许可说明

- 上游为 GPL 系列非 MIT 许可：**独立归档，不并入自写 MIT 内容**。原文保留原 `LICENSE` 与脚本头 `# License: GNU GPL` 声明，中文补写按本项目 MIT 许可撰写。
- 单个源文件均小于 5 MB（最大 `7_Sudo_l.sh` 约 170 KB）；未复制 `.git`、二进制、构建产物与其他目录。

## 取得与校验

- 取得方式：`git clone --depth 1 https://github.com/carlospolop/PEASS-ng.git` 到 `work/20261223-orchestrator/tmp/b07/PEASS-ng`，按上表复制 6 个脚本 + `LICENSE`，未携带 Git 历史。
- 校验：在 `上游原文/` 目录用 PowerShell `Get-FileHash -Algorithm SHA256` 生成 `SHA256SUMS.txt`，格式 `<hash>  ./相对路径`；类 Unix 环境可用 `sha256sum -c SHA256SUMS.txt` 复验。
- 状态：仅静态摘录与阅读，未运行 `linPEAS` 或其任何组成脚本。
