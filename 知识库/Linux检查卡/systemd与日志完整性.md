# systemd 与日志采集完整性

适用系统与版本：systemd 239–257 体系 Linux（RHEL/CentOS/Rocky 8–10、Ubuntu 20.04–24.04、Debian 11–12、SUSE 15），`systemd-journald`、`logrotate`、可选 rsyslog/syslog-ng ｜ 权限与前提：读取 `systemctl`、`journalctl` 全量日志、`/etc/systemd/journald.conf`、`/etc/logrotate.conf` 与 `/var/log` 需 root 或 `adm`/`systemd-journal` 组；只读检查，不重启服务、不清空 journal、不强制轮转 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：journald 字段 `_SYSTEMD_UNIT`、`_COMM`、`_PID`、`_UID`、`PRIORITY`、`_BOOT_ID`、`__REALTIME_TIMESTAMP`、`MESSAGE`、`CODE_FILE`；auditd `DAEMON_START`/`DAEMON_END`/`CONFIG_CHANGE`；无固定数字事件号，写卡时核对 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-LDIAG-03`；基础检查见 [../Linux/防守检查命令卡/日志与审计.md](../Linux/防守检查命令卡/日志与审计.md)，留存策略见 [采集与留存.md](采集与留存.md)，unit 与定时任务见 [定时任务审计.md](定时任务审计.md)。

## 适用系统与版本

- systemd 既管理 unit 生命周期，也通过 `systemd-journald` 提供结构化日志；日志完整性要同时看 unit 状态（异常重启、失败、被 mask）、journal 持久化开关（`Storage=`）、journal 文件校验（`journalctl --verify`）与文本日志轮转（`logrotate` 配置与文件时间连续性）。
- `Storage=volatile` 或 `none` 时重启后 journal 丢失；`Storage=auto` 仅在 `/var/log/journal` 存在时持久化；`SystemMaxUse`、`RuntimeMaxUse`、`MaxRetentionSec` 决定保留上限，过小会导致关键事件被提前清除。
- 日志截断与旋转丢失的判断依据：journal `--list-boots` 中相邻引导段时间不连续、`journalctl --verify` 报校验错误、`DAEMON_START`/`DAEMON_END` 之间出现空窗、`/var/log` 文件大小为 0 或 mtime 早于最近一次启动、`logrotate` 配置 `missingok`/`rotate` 与归档缺失。
- `systemd-analyze verify` 只做 unit 文件语法与依赖静态校验，不加载 unit；`logrotate -d` 为 debug 干跑，不实际轮转，但两者都应仅在授权范围内使用。

## 权限与前提

- 读取 `/var/log/journal/<MACHINE_ID>/*`、`/etc/systemd/journald.conf`、`/etc/systemd/system` 与 `systemctl` 全量 unit 清单需 root；`adm`/`systemd-journal` 组可读取部分 journal。
- 只读约束：不执行 `systemctl start/stop/restart/daemon-reload/mask/unmask`、`journalctl --vacuum-* --rotate --flush`、`logrotate -f`；不编辑 unit 或 journald 配置。
- 占位符：`<UNIT>`（服务或 timer 单元名）、`<LOG_PATH>`（导出检查输出路径）、`<START_TIME>`、`<END_TIME>`、`<UNIT_FILE>`（待校验 unit 文件路径）。

## 完整命令

unit 状态与配置（只读）：

```bash
# 1) 运行与失败服务、整体单元状态、被 mask 的单元
systemctl list-units --type=service --all --no-pager 2>/dev/null | tee '<LOG_PATH>/units.txt'
systemctl list-units --type=service --state=running,failed --no-pager
systemctl --failed --no-pager
systemctl list-unit-files --state=masked,enabled --no-pager | head -40

# 2) 指定 unit 的启动配置、可执行路径、重启策略与启用状态
systemctl status <UNIT> --no-pager -l 2>/dev/null
systemctl cat <UNIT> --no-pager 2>/dev/null
systemctl show <UNIT> -p ExecStart -p User -p Group -p Restart -p RestartUSec -p ConditionPathExists 2>/dev/null
systemctl is-enabled <UNIT> 2>/dev/null
systemd-analyze verify '<UNIT_FILE>' 2>&1
```

journal 持久化、完整性与关键日志：

```bash
# 1) 持久化开关与磁盘占用、文件校验
grep -vE '^\s*(#|$)' /etc/systemd/journald.conf /etc/systemd/journald.conf.d/*.conf 2>/dev/null
ls -ld /var/log/journal /var/log/journal/* /run/log/journal 2>/dev/null
journalctl --disk-usage 2>/dev/null
journalctl --verify 2>&1 | tail -20
journalctl --list-boots --no-pager 2>/dev/null | tee '<LOG_PATH>/boots.txt'

# 2) 跨启动、按优先级、按 unit 与内核日志检索
journalctl -b -1 --no-pager 2>/dev/null | tail -30
journalctl -p warning..emerg --since '<START_TIME>' --until '<END_TIME>' --no-pager | tail -80
journalctl -u <UNIT> --since '<START_TIME>' --no-pager | tail -60
journalctl _UID=0 --since '-24h' --no-pager | tail -40
journalctl -k --since '-24h' --no-pager | tail -40
```

文本日志轮转与连续性核对：

```bash
# 1) logrotate 干跑（仅显示将执行的动作，不修改文件）与配置
logrotate -d /etc/logrotate.conf 2>&1 | tail -40
grep -vE '^\s*(#|$)' /etc/logrotate.conf /etc/logrotate.d/* 2>/dev/null | head -60

# 2) 关键日志文件的大小、修改时间与归档清单
stat -c '%n size=%s mtime=%y' /var/log/syslog /var/log/messages /var/log/auth.log /var/log/secure 2>/dev/null
ls -la /var/log/ | head -40
find /var/log -maxdepth 2 -type f \( -name '*.gz' -o -name '*.[0-9]' \) -printf '%TY-%Tm-%Td %TH:%TM %s %p\n' 2>/dev/null | sort | tail -30
```

## 预期输出或字段样例

- `systemctl --failed` 样例（合成）：`0 loaded units listed.` 为正常；列出 `<UNIT> loaded failed failed <DESCRIPTION>` 表示单元失败，需查 `journalctl -u <UNIT>` 与 `systemctl status <UNIT>`。
- `systemctl cat <UNIT>` 样例（合成）：`[Service]` 段含 `ExecStart=<PATH>`、`User=<USER>`、`Restart=always`；`ExecStart` 指向 `/tmp`、`/dev/shm` 或用户可写目录且非预期服务时属于异常线索。
- `systemctl list-unit-files --state=masked` 出现安全审计、日志或 EDR 相关 unit 被 mask，属于高优先级复核项。
- `grep -vE ... /etc/systemd/journald.conf` 样例（合成）：`Storage=persistent`、`SystemMaxUse=1G`、`MaxRetentionSec=1month`；`Storage=none` 或 `Storage=volatile` 表示重启后不保留系统日志。
- `journalctl --verify` 样例（合成）：`PASS: /var/log/journal/<MACHINE_ID>/system.journal`；出现 `FAIL:`、`corrupt`、`checksum` 等字样表示 journal 文件损坏或被截断。
- `journalctl --list-boots` 样例（合成）：`0 <BOOT_ID_0> Mon 2026-12-24 ...` 与 `-1 <BOOT_ID_1> Mon 2026-12-22 ...`；相邻引导段之间存在长空窗或与启动时间不匹配，需核对是否存在停机、日志清理或 journal 丢失。
- `journalctl -p warning..emerg` 行样例（合成）：`Dec 24 00:00:00 <HOSTNAME> systemd[1]: <UNIT>: Main process exited, code=exited, status=1/FAILURE`；`PRIORITY` 0–3 对应 emerg/alert/crit/err，`_SYSTEMD_UNIT` 可用于聚合。
- `logrotate -d` 输出中的 `rotating pattern:`、`considering log ...`、`log needs rotating` 为干跑诊断；不产生实际轮转文件。

## 失败或空结果判据

- `systemctl` 报 `System has not been booted with systemd as init system (PID 1)`：非 systemd 主机或容器；journald 相关步骤不适用，转查文本日志 `/var/log/syslog`、`/var/log/messages` 与 auditd。
- `journalctl --verify` 报 `FAIL:` 或 `File corruption detected`：journal 文件损坏或被截断；保留原始文件与校验输出，结合 `journalctl --list-boots`、auditd `DAEMON_START`/`DAEMON_END` 与外部日志转发确认缺口范围，不在本机尝试修复。
- `journalctl` 报 `No journal files were found`：未持久化且已重启，或 `Storage=none`；核对 `/etc/systemd/journald.conf`、`/run/log/journal` 与文本日志。
- `journalctl` 提示 `You are currently not seeing messages from other users and the system`：权限不足，需 root 或加入 `systemd-journal` 组。
- `systemd-analyze verify '<UNIT_FILE>'` 报语法/依赖警告：unit 文件不可加载或存在悬空依赖；只读记录，不修改文件。
- `stat` 显示日志文件 `size=0` 或 `mtime` 早于系统最近启动时间：日志未写入、被截断或轮转后未重建；结合 `logrotate` 状态文件（常见 `/var/lib/logrotate/status`）与归档清单判断。
- 空结果不等于无异常：失败 unit 可能已被清理、日志可能已远端转发；需同时核对远端 `<LOG_PATH>` 或 SIEM 中的对应主机记录。

## 对应事件与日志字段

- journald 结构化字段：`_SYSTEMD_UNIT`、`_SYSTEMD_INVOCATION_ID`、`_COMM`、`_PID`、`_UID`、`_GID`、`_HOSTNAME`、`_BOOT_ID`、`_TRANSPORT`、`PRIORITY`（`0` emerg–`7` debug）、`SYSLOG_IDENTIFIER`、`MESSAGE`、`CODE_FILE`、`CODE_LINE`、`__REALTIME_TIMESTAMP`、`__MONOTONIC_TIMESTAMP`。
- systemd 常见消息文本：`Started <UNIT>`、`Stopped <UNIT>`、`Failed to start <UNIT>`、`Main process exited, code=exited, status=<STATUS>`、`Scheduled restart job`（版本与本地化措辞不同，写卡时核对）。
- auditd 关联：`DAEMON_START`/`DAEMON_END`（auditd 启停与轮转边界）、`CONFIG_CHANGE`（规则或配置变更）、`SYSCALL`（`comm="systemctl"` 或 `comm="journalctl"`，需配置 `execve` 规则）；日志路径 `<LOG_PATH>` 含 `/var/log/audit/audit.log`、`/var/log/journal/<MACHINE_ID>/system.journal`、`/run/log/journal/...`、`/var/log/syslog`、`/var/log/messages`、`/var/log/auth.log`、`/var/log/secure`。
- 无固定数字事件号（`<EVENT_ID>` 写卡时核对）；journald 检索以字段和优先级为主，不假定存在 Windows 式事件 ID。

## 来源与许可

来源：项目补写，对照 `systemctl(1)`、`journalctl(1)`、`systemd-analyze(1)`、`journald.conf(5)`、`systemd.unit(5)`、`logrotate(8)` 手册页与 systemd 官方文档（https://systemd.io/），并参考库内 [../Linux/防守检查命令卡/日志与审计.md](../Linux/防守检查命令卡/日志与审计.md)；版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用 systemd 与手册页按 LGPL-2.1+/各项目许可，未复制原文；适用条件：仅在授权主机做只读检查，原始 journal 与 unit 配置不写入正式文档。

## 证据状态

证据状态：文档核对。未在靶场执行命令或验证输出，样例均为合成值与占位符。
