# Linux 主机枚举与发现机制（R-AUDIT-33）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 91 行，补齐用户/组/capability/sudo/服务/定时任务/挂载/网络/包信息枚举来源、权限要求与日志痕迹。上游公开检查脚本归档见 [上游原文/README.md](上游原文/README.md)，逐文件哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**静态摘录**。仅对照固定提交的 linPEAS 枚举脚本头部声明、路径与关键代码摘录来源与前提；未运行 linPEAS 或任何组成脚本，未对真实主机执行枚举。示例路径与占位符仅用于隔离靶场核对。

## 1. 枚举来源与权限要求总览

| 主题 | 主要来源 / 命令 | 所需权限 | 典型日志痕迹 |
| --- | --- | --- | --- |
| 用户与组 | `/etc/passwd`、`/etc/group`、`/etc/shadow`（仅特权可读）、`id`、`getent passwd/group` | 普通用户可读前两者；`/etc/shadow` 需 root | `auditd` 对 `/etc/passwd`、`/etc/group`、`/etc/shadow` 的 `OPEN`/`READ`（4656/4663 类） |
| capability | `/proc/<pid>/status` 的 `CapInh/CapPrm/CapEff/CapBnd/CapAmb`、`capsh --decode`、`getcap -r` | 普通用户可读自身进程；遍历全系统需相应读权限 | `EXECVE` `capsh`/`getcap`；`/proc/<pid>/status` 访问 |
| sudo | `sudo -V`、`sudo -l -n` 或带口令、`/etc/sudoers`、`/etc/sudoers.d/*` | 版本查询无需特权；规则列举需目标用户口令或已缓存凭证/特权 | `sudo` 日志（`journald`/`syslog`/`auth.log`）、`auditd` `USER_AUTH`/`EXECVE` |
| 定时任务 | `/etc/crontab`、`/etc/cron.*`、`/var/spool/cron/`、`crontab -l`、systemd timers | 系统文件普通用户可读；其他用户 crontab 需特权 | `crontab` 执行记录、`auditd` 对 spool 目录访问 |
| 服务与 systemd | `systemctl list-units`、`systemctl cat`、单元文件可执行路径与环境文件权限 | 列表普通用户可读；单位定义与部分状态需特权 | `systemd` journal、`auditd` `EXECVE` `systemctl` |
| 挂载与文件系统 | `/etc/fstab`、`/proc/mounts`、`mount`、`findmnt`、`find -perm -4000` | 普通用户可读；SUID/SGID 全盘扫描会产生大量读 | `auditd` `SYSCALL` `mount`、`OPEN` |
| 网络与包信息 | `ip addr`/`ip route`/`ss -tulpn`、`/proc/net/*`、发行版包管理器查询（如 `dpkg -l`、`rpm -qa`） | 普通用户可读地址与监听；部分进程归属需特权 | `EXECVE` 网络/包查询命令、包管理器日志 |

## 2. 机制与材料拆解

### 2.1 sudo 版本与规则枚举

上游 [2_Sudo_version.sh](上游原文/PEASS-ng/linPEAS/builder/linpeas_parts/1_system_information/2_Sudo_version.sh) 第 1–8 行声明：

> `# Title: System Information - Sudo Version`
> `# ID: SY_Sudo_version`
> `# Description: Inspect bounded, known sudo paths for upstream version candidates, including the sudo mailer privilege-drop flaw.`
> `# Mitre: T1548.003,T1068`

该脚本从受控路径集合中查找 `sudo` 候选并读取版本，提示版本与已知上游缺陷对照；发行版补丁状态仍需单独核对（见 2.5）。上游 [7_Sudo_l.sh](上游原文/PEASS-ng/linPEAS/builder/linpeas_parts/6_users_information/7_Sudo_l.sh) 第 1–8 行：

> `# Title: Users Information - Sudo -l`
> `# ID: UG_Sudo_l`
> `# Description: Checking 'sudo -l', sudoers files, directly writable sudo scripts, privileged config, ...`
> `# Mitre: T1548.003`

脚本同时检查 `sudo -l -n`、缓存凭证输出、sudoers 策略文件与可写 sudo 脚本等条件；普通用户执行 `sudo -l` 会触发认证日志，这是重要的检测观测面。

### 2.2 capability 与 SUID/SGID 枚举

上游 [4_Capabilities.sh](上游原文/PEASS-ng/linPEAS/builder/linpeas_parts/8_interesting_perms_files/4_Capabilities.sh) 第 1–17 行与第 33–51 行：

> `# Title: Interesting Permissions Files - Capabilities`
> `# ID: IP_Capabilities`
> `# Mitre: T1548.001,T1068`
> `cat "$cap_status_file" | grep Cap | while read -r cap_line; do`
> `  cap_name=$(echo "$cap_line" | awk '{print $1}')`
> `  cap_value=$(echo "$cap_line" | awk '{print $2}')`
> `  ... echo "$cap_name$cap_sep$(capsh --decode=0x"$cap_value" 2>/dev/null | ...)"`
> `print_3title "Current shell capabilities" "T1548.001"`
> `print_cap_status "/proc/$$/status" "  "`

即 capability 枚举以 `/proc/<pid>/status` 的 `Cap*` 十六进制值为输入，用 `capsh --decode` 展开；`CapEff`（有效集）被单独高亮。上游 [1_SUID.sh](上游原文/PEASS-ng/linPEAS/builder/linpeas_parts/8_interesting_perms_files/1_SUID.sh) 第 1–8 行：

> `# Title: Interesting Permissions Files - SUID`
> `# ID: IP_SUID`
> `# Description: SUID - Check easy privesc, exploits, write perms, risky file placement, shell copies, and identity-helper candidates`
> `# Mitre: T1548.001`

SUID/SGID 检查以 `find`/`stat`/`readelf`/`ldd` 类只读查询为主，关注属主、权限位、可执行路径是否可写及是否存在已知可利用程序。枚举结果本身不等于漏洞成立，必须结合版本、挂载选项（`nosuid`、`noexec`）与能力位判断。

### 2.3 定时任务枚举

上游 [7_Cron_jobs.sh](上游原文/PEASS-ng/linPEAS/builder/linpeas_parts/4_procs_crons_timers_srvcs_sockets/7_Cron_jobs.sh) 第 1–6 行：

> `# Title: Processes & Cron & Services & Timers - Cron jobs and Wildcards`
> `# ID: PR_Cron_jobs`
> `# Description: Enumerate system cron jobs and check for privilege escalation vectors`
> `# Mitre: T1053.003`

脚本枚举系统 cron 文件、spool 与用户 crontab，并检查通配符、可写脚本、环境变量与计划命令路径等条件；读取 `/var/spool/cron/` 与其他用户 crontab 通常需要特权。

### 2.4 systemd 服务与定时器枚举

上游 [11_Systemd.sh](上游原文/PEASS-ng/linPEAS/builder/linpeas_parts/4_procs_crons_timers_srvcs_sockets/11_Systemd.sh) 第 1–13 行：

> `# Title: System Information - Systemd`
> `# ID: SY_Systemd`
> `# Description: Check systemd version, service misconfigurations, and readable or writable service environment files:`
> `#   - Systemd release (distribution package and patch status require separate verification)`
> `#   - Services running as root that could be exploited`
> `#   - Services with dangerous capabilities that could be abused`
> `#   - Services with writable paths that could be used to inject malicious code`
> `#   - Writable environment files consumed by active root services`

枚举对象包括 systemd 版本、以 root 运行的服务、具备危险 capability 的服务、可写可执行路径与活动 root 服务读取的环境文件；脚本明确要求发行版包与补丁状态另行核对。

### 2.5 挂载、网络与包信息的枚举边界

挂载信息来自 `/etc/fstab`、`/proc/mounts`、`findmnt`；网络信息来自 `ip addr`/`ip route`/`ss -tulpn` 与 `/proc/net/*`；包信息来自发行版包管理器查询与 `/var/log/dpkg.log`、`/var/log/yum.log` 等日志。上述来源在所选 6 个脚本中不作为独立条目归档，写具体枚举卡时按现场发行版与权限「写卡时核对」。已经归档的 `SY_Sudo_version` 与 `SY_Systemd` 头部也明确指出发行版补丁状态需独立验证，不能把上游版本候选当作本机已确认缺陷。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 集中读取账户/权限文件 | `auditd` `SYSCALL` `openat` 对 `/etc/passwd`、`/etc/group`、`/etc/shadow`、`/etc/sudoers*` 的 `READ`；`EXECVE` `id`/`getent`/`capsh`/`getcap` 短时间内密集出现 | 资产管理、配置管理（Ansible/Puppet/Salt）、合规基线扫描与登录流程都会读取这些文件；按进程签名与调度窗口白名单 | T1548.001、T1548.003（与对应动作关联）；总发现类「写卡时核对」 |
| `sudo -l` / `sudo -V` 探测 | `auth.log`/`journald` 中 `sudo:` 会话与 `command not allowed`/认证失败序列；`auditd` `USER_AUTH`、`EXECVE` | 用户自查权限与运维脚本为常态；关注非交互 shell 下反复尝试或跨多账号枚举 | T1548.003 |
| cron / systemd 配置枚举 | `EXECVE` `crontab -l`、`systemctl list-units`/`cat`；`auditd` 对 `/etc/cron.*`、`/var/spool/cron`、`/etc/systemd/system` 的读访问 | 定时任务审计与监控自检会产生同样读取；结合进程树与时间段判断 | T1053.003、写卡时核对（服务发现项） |
| 全盘 SUID/capability 扫描 | 大量 `newfstatat`/`getxattr`/`execve` 覆盖多文件系统；`find`/`getcap` 进程命令行 | 软件安装、备份校验与合规扫描会遍历文件系统；按进程基线与 I/O 突发收敛 | T1548.001 |
| 挂载/网络/包信息批量查询 | `EXECVE` `mount`/`findmnt`/`ip`/`ss`/`dpkg -l`/`rpm -qa` 密集序列；`auditd` `SYSCALL` `mount` | 网络巡检、资产清点与系统升级前检查为常态；需与异常进程树关联 | 写卡时核对 |

核对清单（仅在授权隔离靶场或自有资产上执行）：

- [ ] 确认 `auditd` 规则覆盖 `/etc/passwd`、`/etc/group`、`/etc/shadow`、`/etc/sudoers*`、`/etc/cron*`、`/etc/systemd/system`，且日志保留周期满足审计需求。
- [ ] 核对 `sudo` 日志是否写入 `journald`/`syslog` 并与 `auditd` `USER_AUTH` 时间对齐。
- [ ] 盘点主机上合法的基线扫描/配置管理进程，建立白名单以降低枚举命令噪声。
- [ ] 按「来源 → 权限要求 → 日志痕迹」逐项核对枚举结果，不把单个读取事件判为入侵结论。
- [ ] 审计输出不记录真实口令、令牌与敏感文件内容，只保留文件/进程/事件字段。

## 4. 来源与许可

- 来源项目：`carlospolop/PEASS-ng`（linPEAS 枚举脚本），<https://github.com/carlospolop/PEASS-ng>，固定提交 `1fc8b8f8164370deef779753893c129f5458eac4`；取得时间 2026-12-24；许可 GPL-2.0-or-later（`LICENSE`：COPYING 声明并附 GNU GPL 全文，Copyright 2019-2024 Carlos Polop Martin）；库内原文 [上游原文/PEASS-ng/](上游原文/PEASS-ng/)。
- 许可边界：GPL 系列非 MIT 许可，**独立归档，不并入自写 MIT 内容**；原文许可与脚本头 `# License: GNU GPL` 原样保留。本文中文补写为项目原创、采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- 适用条件：仅作 Linux 主机枚举来源、权限前提与日志观测的静态核对；挂载/网络/包信息的具体字段与发行版差异「写卡时核对」，不运行上游脚本。
- 证据状态：**静态摘录**（无脚本执行、无实机日志输出）。
