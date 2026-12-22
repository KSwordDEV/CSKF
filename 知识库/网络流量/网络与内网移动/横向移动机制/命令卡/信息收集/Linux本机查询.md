# Linux 主机基础信息查询（R-REC-11）

- 适用系统与版本：Kali GNU/Linux Rolling 2026.3（WSL2，内核 `6.18.33.2-microsoft-standard-WSL2`，x86_64），非 root 用户 `WangWei-CM`（uid 1000，属 `sudo` 组）。
- 前提：本机普通用户权限；`sudo` 需口令时只记录不尝试提权。
- 占位符：无（本机执行）。
- 证据状态：靶场实测（`work/redteam/lab-20261232/raw/run_l1.txt` 第 2–150 行，`raw/run_l3.txt` 全 47 行）。

## 系统、内核与启动时间

```bash
uname -a
cat /etc/os-release
# 部分精简环境没有 last，用 who -b 看启动时间
who -b
```
```bash
date -u +%Y-%m-%dT%H:%M:%SZ   # 统一用 UTC 记录时间
date +%Z%z
```

实测（`run_l1.txt` 第 2–15 行，`run_l3.txt` 第 45 行，`run_l4.txt` 第 21–23 行）：

- `Linux WangWeiCM-Workspace 6.18.33.2-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC Thu Jun 18 21:54:43 UTC 2026 x86_64 GNU/Linux`。
- `PRETTY_NAME="Kali GNU/Linux Rolling"`、`VERSION_ID="2026.3"`、`VERSION_CODENAME=kali-rolling`。
- `who -b`：`system boot 2026-12-21 09:43`；`last` 命令在本机 **未安装**（`last missing`）。
- 时间：`date -u` 输出 `2026-12-22T02:55:09Z`，本地时区 `AST-0400`（大西洋时间 UTC-4），与宿主 Windows 时区一致。

## 账户、组与权限

```bash
id
who
grep -E ':(0|1000):' /etc/passwd
grep -E '^(sudo|adm|docker|root)' /etc/group | head -5
sudo -n -l 2>&1 | head -5
```

实测（`run_l1.txt` 第 16–28 行，`run_l3.txt` 第 13–17 行）：

- `uid=1000(WangWei-CM) gid=1000(WangWei-CM) groups=1000(WangWei-CM),4(adm),24(cdrom),27(sudo),30(dip),46(plugdev),100(users)`。
- `/etc/passwd` 里看到 `root:x:0:0:root:/root:/bin/bash`、`WangWei-CM:x:1000:1000::/home/WangWei-CM:/bin/bash`；`sudo` 组只有 `WangWei-CM`，`docker` 组为空。
- `sudo -n -l` 输出 `sudo: a password is required`（`run_l1.txt` 第 27 行）——`sudo` 可用但需要口令，`-n` 只是探测，不做提权尝试。
- Docker socket 存在但当前用户不在 `docker` 组：`docker ps` 报 `permission denied ... /var/run/docker.sock`（`run_l3.txt` 第 14–17 行）。

## 服务、进程与挂载

```bash
systemctl list-units --type=service --state=running --no-pager | head -15
ps -eo pid,user,comm --sort=pid | head -30
findmnt -rno TARGET,SOURCE,FSTYPE | head -20
df -h / /tmp
```

实测（`run_l1.txt` 第 30–118 行）：

- 运行中的 systemd 服务包括 `cron.service`、`dbus.service`、`getty@tty1.service`、`lightdm.service`、`polkit.service`、`postgresql@18-artex.service`、`postgresql@18-main.service`、`rsyslog.service`、`systemd-journald.service`、`systemd-logind.service`、`systemd-udevd.service`、`udisks2.service`、`user@1000.service`。
- `ps` 显示 PID 1 `systemd`、`cron`、`dbus-daemon`、`rsyslogd`，以及 `samba-dcerpcd`/`rpcd_classic`/`rpcd_winreg` 等 samba 辅助进程。
- 挂载：根文件系统 `/dev/sdd ext4`（1007G，用 61G，剩 896G）；`/proc` proc、`/sys/fs/cgroup` cgroup2、`/dev/shm` tmpfs 等；WSL 环境另有 `/init` rootfs、`/proc/sys/fs/binfmt_misc`。

## 网络与监听

```bash
ip -br addr
ip route
cat /etc/resolv.conf
ss -tuln | head -20
```

实测（`run_l1.txt` 第 78–93 行）：

- `lo` `127.0.0.1/8`，`eth0 172.27.105.129/20`（IPv6 `fe80::.../64`）；默认路由 `via 172.27.96.1 dev eth0`。
- `resolv.conf` 由 WSL 生成：`nameserver 172.27.96.1`。
- `ss -tuln`：`127.0.0.1:5432` 与 `0.0.0.0:55432` 两个 PostgreSQL 监听、`127.0.0.1:323` chrony（`UNCONN`），没有多余服务。

## 失败输出与下一分支

- `sudo -n -l` → `a password is required`：没有免密 sudo；记录为「属于 sudo 组但需口令」，不要贸然尝试口令。
- `/proc/<pid>/environ` 被 `Permission denied`（`run_l3.txt` 第 21 行）：读取其他用户的进程环境变量需要相应权限（root 或同 uid）。
- `last` 未安装：用 `who -b` 或 `journalctl --list-boots` 替代；WSL 里 `utmp/wtmp` 信息通常也不完整。
- `systemctl` 在容器中常报 `not booted with systemd`：那说明不是 systemd 环境，换 `ps`/`service`/`/proc` 视角。

## 对应检测观测

- `whoami`/`id`/`uname`/`ps`/`ss`/`mount` 的连续枚举属于典型 Linux 主机侦察；`/var/log/auth.log` 会记录 `sudo -l` 尝试（包括失败）。
- 监听端口变化可由 `ss`/`netstat` 查出，也可对照防火墙/流量日志。
- WSL 环境下 `/etc/resolv.conf` 自动生成、`eth0` 为 NAT 网段，这是 WSL 特有形态，不要误判为容器网络。

## 来源与许可

- Kali Rolling 2026.3 内置工具实测；原始输出在 `work/redteam/lab-20261232/raw/run_l1.txt`、`run_l3.txt`（本地，被 `.gitignore` 忽略）。
- 项目自行补写，许可 MIT。
