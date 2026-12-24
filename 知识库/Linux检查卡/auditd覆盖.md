# auditd 覆盖检查与字段判读

适用系统与版本：audit-userspace 2.8–4.x（RHEL/CentOS/Rocky 7–10、Ubuntu 20.04–24.04、Debian 11–12、SUSE 15），`auditctl`、`ausearch`、`aureport`、`augenrules`；需内核启用 audit 子系统 ｜ 权限与前提：读取规则、状态与 `/var/log/audit/audit.log` 需 root（或 `audit` 组，视发行版）；只读检查，不增删规则、不 `augenrules --load`、不轮转日志 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：auditd 记录类型 `SYSCALL`、`EXECVE`、`PATH`、`PROCTITLE`、`USER_AUTH`、`USER_ACCT`、`USER_LOGIN`、`USER_CMD`、`USER_ROLE_CHANGE`、`LOGIN`、`CRED_ACQ`、`CRED_DISP`、`CONFIG_CHANGE`、`FEATURE_CHANGE`、`DAEMON_START`/`DAEMON_END`、`AVC`/`USER_AVC`；日志路径 `<LOG_PATH>`=`/var/log/audit/audit.log` ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-LDIAG-04`；基础查询见 [../Linux/防守检查命令卡/日志与审计.md](../Linux/防守检查命令卡/日志与审计.md)，上游审计规则见 [../Linux/审计日志/README.md](../Linux/审计日志/README.md)，留存与丢失计数见 [采集与留存.md](采集与留存.md)。

## 适用系统与版本

- `auditctl -s` 给出审计子系统状态：`enabled`（0 关闭、1 启用、2 不可变）、`failure`（0 静默、1 打印、2 停机）、`backlog_limit`、`lost`（因队列满而丢弃的事件数）、`backlog`（当前积压）、`loginuid_immutable`。`lost` 持续增长或 `backlog` 逼近 `backlog_limit` 表示审计证据不完整。
- `auditctl -l` 列出当前生效规则；`augenrules --check` 对比 `/etc/audit/rules.d/*.rules` 与 `/etc/audit/audit.rules` 是否一致（旧版可能无该选项）。规则一旦以 `-e 2` 设为不可变，未重启前不能修改。
- 覆盖检查需按关键面逐一核对：身份与账户文件（`passwd`/`shadow`/`sudoers`/`sshd_config`）、进程执行（`execve`）、权限提升（`setuid`/`setgid`/`sudo`）、计划任务与 systemd 目录、内核模块与网络配置、审计配置自身变更；各面通过 `-k <KEY>` 关键字检索 `ausearch -k <KEY>`。
- 审计记录类型与字段由规则决定：未配 `EXECVE` 参数记录时 `EXECVE` 类型可能缺失；`ausearch -i` 把数字 UID、syscall、时间转换为可读形式，但原始行仍是核对字段名与数值依据。

## 权限与前提

- root 读取 `/var/log/audit/audit.log` 与执行 `auditctl -s`/`-l`；在容器、WSL 或未加载 audit 子系统的内核上 `auditctl` 会失败，属环境限制。
- 只读约束：不执行 `auditctl -w`/`-a`/`-D`/`-e`、不 `augenrules --load`、不删除或轮转日志；`ausearch`/`aureport` 仅查询。
- 占位符：`<KEY>`（审计规则关键字）、`<PATH>`（被监控路径）、`<START_TIME>`、`<END_TIME>`、`<PID>`、`<USER>`、`<LOG_PATH>`（导出审计日志路径）。

## 完整命令

状态、规则与配置文件核对：

```bash
# 1) 子系统状态（enabled/failure/lost/backlog）与当前生效规则
command -v auditctl >/dev/null && auditctl -s || echo "auditctl not installed"
auditctl -l 2>/dev/null
auditctl -l 2>/dev/null | wc -l
cat /proc/sys/kernel/audit_enabled /proc/sys/kernel/audit_backlog_limit 2>/dev/null
augenrules --check 2>&1 | tail -10

# 2) 规则文件与守护进程配置（只读）
ls -la /etc/audit/audit.rules /etc/audit/rules.d/ 2>/dev/null
grep -E '^(-b|-f|-e)' /etc/audit/audit.rules /etc/audit/rules.d/*.rules 2>/dev/null
grep -vE '^\s*(#|$)' /etc/audit/auditd.conf 2>/dev/null
ls -la /var/log/audit/ 2>/dev/null
systemctl status auditd --no-pager 2>/dev/null | head -20
```

典型查询与字段判读：

```bash
# 1) 按关键字、时间窗、消息类型、路径、可执行文件检索（-i 可读输出）
ausearch -k <KEY> -i -ts <START_TIME> -te <END_TIME> 2>/dev/null | tail -80
ausearch -m EXECVE -ts <START_TIME> -i 2>/dev/null | tail -50
ausearch -m USER_AUTH,USER_ACCT,USER_LOGIN,LOGIN -ts today -i 2>/dev/null | tail -50
ausearch -m CONFIG_CHANGE,FEATURE_CHANGE -ts today -i 2>/dev/null | tail -30
ausearch -f <PATH> -i -ts recent 2>/dev/null | tail -50
ausearch -p <PID> -i -ts today 2>/dev/null | tail -40

# 2) aureport 汇总：认证、登录失败、关键字、配置变更、可执行程序
aureport -au -i 2>/dev/null | tail -30
aureport --login --failed -i 2>/dev/null | tail -20
aureport -k -i 2>/dev/null | tail -30
aureport -m CONFIG_CHANGE -i 2>/dev/null | tail -20
aureport -x -i 2>/dev/null | tail -20

# 3) 原始行核对字段名与原始数值（ausearch -i 可能改变显示形式）
tail -5 /var/log/audit/audit.log 2>/dev/null
ausyscall x86_64 ptrace 2>/dev/null
```

## 预期输出或字段样例

- `auditctl -s` 样例（合成）：`enabled 1`、`failure 1`、`pid <PID>`、`rate_limit 0`、`backlog_limit 8192`、`lost 0`、`backlog 0`、`loginuid_immutable 0 unlocked`。`enabled 0` 表示未启用；`lost` 非 0 表示丢事件；`backlog` 持续接近上限表示采集积压。
- `auditctl -l` 样例（合成）：`-w /etc/passwd -p wa -k identity`、`-a always,exit -F arch=b64 -S execve -F key=exec`、`-e 2`；末尾 `-e 2` 表示规则不可变。
- 原始 `SYSCALL` 行样例（合成）：`type=SYSCALL msg=audit(1767225600.123:456): arch=c000003e syscall=59 success=yes exit=0 a0=... ppid=1 pid=<PID> auid=1000 uid=0 euid=0 tty=pts0 comm="bash" exe="/usr/bin/bash" key="exec"`；同 `msg=audit(...)` 序号还关联 `type=EXECVE`（`argc`、`a0`…）、`type=PATH`（`name`、`inode`、`nametype`）、`type=PROCTITLE`（`proctitle`）。
- 登录与认证样例（合成）：`type=USER_AUTH msg=audit(...): ... acct="<USER>" exe="/usr/sbin/sshd" res=failed`；`type=LOGIN msg=audit(...): ... addr=<SOURCE_IP> terminal=ssh res=success`；`type=USER_CMD msg=audit(...): ... cmd="<COMMAND>" res=success`。
- `ausearch` 无命中输出 `<no matches>` 或 `----`（随版本不同）；`aureport -k` 列出 `Key`、`Count`、`Timestamp Range`。
- 异常判据：`lost` 增长、`enabled 0`、`auditctl -l` 输出 `No rules`、缺少账户/执行/配置变更关键规则、审计日志目录中归档文件缺失或时间戳断层、`CONFIG_CHANGE` 出现在非变更窗口、`USER_AUTH` 连续失败后紧接 `res=success`。

## 失败或空结果判据

- `auditctl -s` 报 `Error sending status request (Operation not permitted)`：无 root 或内核未启用审计（WSL/部分容器常见）；转查 `journalctl`/文本日志与 EDR，并在结论中标注审计不可用。
- `auditctl -l` 输出 `No rules` 且 rc=0：未配置规则，空 `ausearch` 结果不能解释为「无异常行为」。
- `ausearch` 报 `The audit log file(s) not found`：检查 `/etc/audit/auditd.conf` 中 `log_file` 与 `/var/log/audit/` 目录；日志被轮转或转发时按 `<LOG_PATH>` 检索归档。
- `ausearch` 输出 `<no matches>`：可能是时间窗、关键字或规则缺失；先核对 `auditctl -l` 中是否存在对应 `-k <KEY>` 和 `-S` 规则，再扩大时间窗。
- `augenrules --check` 报选项不支持或 `audit.rules does not exist`：旧版 auditd 或未使用 augenrules；直接对照 `/etc/audit/rules.d/*.rules` 与 `/etc/audit/audit.rules` 并记录版本。
- `aureport -k` 只有计数而无某 `<KEY>`：该规则未产生事件或被命中过滤；核对规则动作 `always`/`never` 与字段过滤（`-F`）。
- 审计日志自身可被具备 root 权限的攻击者干预；判定须结合远端转发日志、时间同步与文件完整性结果。

## 对应事件与日志字段

- 记录类型：
  - 身份与认证：`USER_AUTH`（`acct`、`exe`、`res`、`uid`、`auid`、`ses`）、`USER_ACCT`、`USER_LOGIN`、`USER_START`/`USER_END`、`CRED_ACQ`/`CRED_DISP`、`LOGIN`（`addr`、`terminal`、`acct`、`res`）、`USER_CMD`（`cmd`、`exe`、`res`）、`USER_ROLE_CHANGE`。
  - 进程与文件：`SYSCALL`（`arch`、`syscall`、`success`、`exit`、`a0`–`a3`、`pid`、`ppid`、`uid`、`euid`、`suid`、`fsuid`、`auid`、`tty`、`comm`、`exe`、`key`）、`EXECVE`（`argc`、`a0`…）、`PATH`（`name`、`inode`、`dev`、`nametype`、`mode`、`uid`、`gid`）、`PROCTITLE`（`proctitle`）。
  - 配置与策略：`CONFIG_CHANGE`（`auid`、`ses`、`op`、`key`、`list`、`res`）、`FEATURE_CHANGE`、`DAEMON_START`/`DAEMON_END`（日志轮转与启停）、`AVC`/`USER_AVC`（`scontext`、`tcontext`、`tclass`、`permissive`）、`SECCOMP`。
- 日志路径 `<LOG_PATH>`：`/var/log/audit/audit.log`（按 `auditd.conf` 的 `log_file` 核对）与轮转文件；状态字段 `enabled`、`failure`、`backlog_limit`、`lost`、`backlog` 来自 `auditctl -s`。
- syscall 号随架构不同（如 x86_64 `execve=59`、`ptrace=101`），用 `ausyscall <ARCH> <NAME>` 核对；具体 `<EVENT_ID>` 不适用 auditd（按记录类型与 `key` 检索，写卡时核对现场规则命名）。

## 来源与许可

来源：项目补写，对照 `auditctl(8)`、`ausearch(8)`、`aureport(8)`、`ausyscall(8)`、`augenrules(8)`、`auditd.conf(5)`、`audit.rules(7)` 手册页与 audit-userspace（https://github.com/linux-audit/audit-userspace），并参考库内 [../Linux/审计日志/README.md](../Linux/审计日志/README.md) 与 [../Linux/防守检查命令卡/日志与审计.md](../Linux/防守检查命令卡/日志与审计.md)；版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用 audit-userspace 文档按 GPL-2.0 与上游许可，未复制原文；适用条件：仅在授权主机做只读覆盖检查，原始审计输出留 `<LOG_PATH>` 或 `work/`，不写入正式文档。

## 证据状态

证据状态：文档核对。未在靶场执行命令或验证规则命中，输出均为合成示例与占位符。
