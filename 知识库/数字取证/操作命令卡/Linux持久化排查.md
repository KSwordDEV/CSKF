# Linux 持久化排查（R-DFIR-17）

- 适用系统与版本：Linux；实测 Kali GNU/Linux Rolling 2026.3，WSL2 内核 6.18.33.2-microsoft-standard-WSL2，systemd 环境。
- 前提：只读查看即可；`~/.ssh`、`/etc` 等目录普通用户能读多数文件，写操作（如 `systemctl disable`）需要 root，只在确认恶意后执行。
- 占位符：`<USER>`（被排查账户名）。
- 证据状态：靶场实测（`work/redteam/lab-20261228/raw/run1.txt` 第 275–302 行、`raw/run7.txt` 第 35–62 行、`raw/run9.txt` 第 71–146 行、`raw/run11.txt` 第 5–28 行）。

## systemd 服务与定时器

```bash
# 当前正在运行的服务（run7 实测：cron、dbus、getty、lightdm、polkit、postgresql@18-artex/main）
systemctl list-units --type=service --state=running --no-pager
# 开机自启的服务（run1 实测：binfmt-support、cron、getty@、haveged）
systemctl list-unit-files --state=enabled --no-pager
# 定时器：比 crontab 更隐蔽的持久化点（run11 实测 6 个：dpkg-db-backup/logrotate/man-db/ntpsec-rotate-stats/apt-daily-upgrade/apt-daily）
systemctl list-timers --all --no-pager
```

实测（`run1.txt:276-280`）：`UNIT FILE / STATE / PRESET` 三列，enabled 的 4 个都是 Kali 自带服务；`run11.txt:6-13` 给出 `NEXT / LEFT / LAST / PASSED / UNIT / ACTIVATES`，能直接看到上次和下次触发时间。判读：新出现的 `.timer` 或 `.service` 都算可疑点，按 `systemctl cat <unit>` 看它实际执行什么命令。

## cron 与定时任务

```bash
# 当前用户 crontab（run1 实测：no crontab for WangWei-CM）
crontab -l
# 系统级 cron 目录（run1/run9 实测：e2scrub_all geoipupdate john ntpsec php sysstat tiger 共 7 个）
ls -l /etc/cron.d /etc/cron.daily /etc/cron.hourly /etc/cron.weekly /etc/cron.monthly
```

判读：`/etc/cron.d` 里带软件包名的文件多为发行版自带；可疑的是名字陌生、内容里出现 `curl|sh`、写进 `/tmp`、指向 `/dev/shm` 或 base64 解码的条目。

## 动态链接器与内核模块

```bash
# ld.so.preload 注入：文件存在即高风险（run1 实测：不存在）
ls -l /etc/ld.so.preload 2>&1
# 已加载内核模块（run1 实测 lsmod 列 intel_rapl_msr 等常规模块）
lsmod | head
# 全部模块列表（lsmod 的原始来源）
cat /proc/modules | wc -l
```

实测（`run1.txt:281-286`）：`ls: cannot access '/etc/ld.so.preload': No such file or directory`；`lsmod` 头 `Module / Size / Used by`，5 行都是 Intel 电源管理与电池模块。判读：`/etc/ld.so.preload` 里出现的 `.so` 会被所有进程加载，是常见 rootkit 入口；`lsmod` 里出现与硬件不符、随机命名或 `Used by` 计数为负的模块要查来源。

## SSH 授权密钥与 shell 启动文件

```bash
# 授权密钥（只有 known_hosts=出站记录，没有 authorized_keys=没有入站免密）
ls -la ~/.ssh
# 一次性列出所有 authorized_keys
cat ~/.ssh/authorized_keys 2>/dev/null
# 启动文件与大小/时间（run7 实测 .bashrc 5578 字节、.profile 807 字节，无 .bash_profile）
ls -l ~/.bashrc ~/.profile ~/.bash_profile 2>&1
# 快速找启动文件里的外连/下载特征
grep -nE 'curl|wget|base64|/dev/tcp|http' ~/.bashrc ~/.profile ~/.bash_profile 2>/dev/null
```

实测（`run1.txt:287-292`）：`~/.ssh` 只有 `agent/`、`known_hosts`、`known_hosts.old`，没有 `authorized_keys`；`run7.txt:48-53` 显示 `~/.bash_profile` 不存在，`.bash_history` 89 行。判读：`known_hosts` 记录该主机主动连过哪些 SSH 目标，`authorized_keys` 才代表别人能连进来；启动文件里出现 `curl|bash` 模式要展开原文看。

## SUID、世界可写目录、新近修改的文件

```bash
# SUID root 程序（run9 实测 12 个：exim4、pppd、mount.nfs、mount.cifs、ssh-keysign、dbus-daemon-launch-helper、Xorg.wrap、chrome-sandbox、kismet 2 个、passwd、mount）
find / -xdev -perm -4000 -type f -ls 2>/dev/null
# 世界可写目录（run9 实测 /tmp /var/tmp /dev/shm 下的 lab6 临时目录；排查时忽略自己的实验目录）
find /tmp /var/tmp /dev/shm -maxdepth 2 -type d -ls 2>/dev/null
# 最近 3 天被改动的系统文件（run9 实测：/etc/shadow /etc/passwd /etc/group、/etc/bind/rndc.key 等安装痕迹）
find /etc /usr/local/bin -maxdepth 2 -mtime -3 -type f -ls 2>/dev/null
# 按时间翻包管理器近期安装（run9/run11：apt/history.log 7707 字节 Dec 21 20:51）
ls -lt /var/log/apt/history.log /var/log/dpkg.log /var/log/*.log 2>/dev/null | head
```

判读：SUID 列表与发行版基线对比，多出来的一律可疑；`find -mtime` 能快速定位攻击时段内的落盘，但装软件也会改这些文件，需要和 apt 日志交叉确认。

## 账户与 WebShell

```bash
# 有 shell 的或 UID>=1000 的账户（run9 实测末尾：alice、bob 为本机实验用户，shell 是 /usr/sbin/nologin）
getent passwd | tail
awk -F: '($3>=1000 || $7 !~ /nologin|false|sync$/) {print $1,$3,$6,$7}' /etc/passwd
# WebShell 常见后缀（run9 实测：/var/www /usr/share/nginx /etc/nginx 下无 php/jsp/aspx）
find /var/www /usr/share/nginx /etc/nginx -maxdepth 3 \( -name '*.php' -o -name '*.jsp' -o -name '*.aspx' \) 2>/dev/null
```

判读：`/etc/passwd` 末尾突然多个 UID 0 或普通 shell 的账户（如 `toor`、`support`）要立刻核对；WebShell 文件不一定在 `/var/www`，还会放在上传目录、缓存目录，按修改时间和 `<?php` 特征扩范围找。

## 审计与日志状态

```bash
# 审计守护状态（run11 实测：auditd.service disabled 且 inactive dead → 系统没开审计）
systemctl status auditd --no-pager | head -5
# 日志文件大小/时间（run11 实测：auth.log 130874、cron.log 28591、kern.log 165408、apt/history.log 7707、dpkg.log 90501、suricata.log 5977）
ls -lt /var/log/*.log /var/log/*/*.log 2>/dev/null | head -10
```

判读：auditd 是 dead 的话 `ausearch`/`aureport` 没数据可查；多数日志被 rsyslog 写到 `auth.log`/`cron.log`，看大小和时间是否在攻击窗口内（日志被截断或时间断了都是痕迹）。

## 失败输出与下一分支

- `ls: cannot access '/etc/ld.so.preload': No such file or directory` → 没有 preload 注入，属于正常结果；不是命令出错。
- `find: '/proc/...' Permission denied` 噪声 → 用 `-xdev` 并 `2>/dev/null`，只查根文件系统。
- 没有 root 时 `systemctl cat` 读不到某 unit → 直接读 `/etc/systemd/system/<unit>` 文件本体。
- `~/.ssh` 里只有 `known_hosts` → 说明没有 SSH 公钥持久化；下一步转向 cron/服务/启动文件。
- 「没发现」不等于干净：只覆盖了本机用户态文件，内核 rootkit 需另外取证（内存镜像、`/proc/kallsyms` 与基线比对）。

## 对应检测观测

- `list-unit-files --state=enabled` 新增的 `*.service`／`*.timer`、`/etc/cron.d` 新文件、`/etc/ld.so.preload` 出现，都是主机 EDR 基线告警项。
- 审计日志里应能看到 `systemctl enable`、`crontab -e`、`authorized_keys` 写入、`chmod u+s` 的进程与父进程链（本机 auditd 为 dead，所以实测没有这类记录）。
- 这次实验里 `alice`/`bob` 是前面靶场 Domains 建的账户，属于已知的测试残留，排查时按基线排除。

## 来源与许可

- 命令来自 systemd、procps、GNU findutils、util-linux 与 Kali 实测（`run1.txt`、`run7.txt`、`run9.txt`、`run11.txt`）；项目自行补写，许可 MIT。
