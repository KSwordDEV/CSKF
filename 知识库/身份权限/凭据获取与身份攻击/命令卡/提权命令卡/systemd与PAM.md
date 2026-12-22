# systemd、PAM 与 cron 配置检查（R-CRD-07）

- 适用系统与版本：Kali GNU/Linux Rolling 2026.3（WSL2，systemd 运行中）。
- 前提：授权范围内；检查可写 unit/配置文件、定时器、PAM 与 cron 是否由非特权用户可以改动。本批以 root 列出「可写」文件，普通用户的可写集合需另行确认。
- 占位符：无。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_k2.txt`、`run_k3.txt`）。

## systemd unit 与配置的可写面

```bash
# 找 unit/配置中属主不是 root 或组/其他可写的文件
find /etc/systemd /usr/lib/systemd -type f -writable 2>/dev/null
systemctl list-timers --all --no-pager
```

实测（`run_k2.txt:94-116`）：root 下可写列表含 `journald.conf`、`sleep.conf`、`logind.conf`、`system.conf`、`user.conf`、`pstore.conf`、`networkd.conf`、`portspoof.service.d/override.conf`、`systemd-measure`、`user.conf.d/10-coredump-debian.conf`；这些是 root 自己可写，不代表普通用户可写。定时器 8 个：`dpkg-db-backup`、`logrotate`、`ntpsec-rotate-stats`、`apt-daily-upgrade`、`man-db`、`apt-daily`、`fstrim`、`systemd-tmpfiles-clean`（`run_k2.txt:106-116`）。

## PAM 配置

```bash
ls -l /etc/pam.d
find /etc/pam.d -type f -writable 2>/dev/null
```

实测（`run_k2.txt:117-130`）：`/etc/pam.d` 下 `chfn/chpasswd/chsh/common-*` 等均为 `-rw-r--r-- root:root`；root 下可写的 5 个是 `common-session-noninteractive`、`radiusd`、`runuser-l`、`passwd`、`lightdm-greeter`。PAM 文件被普通用户可写才是提权面，此处不是；重点核对属主与 ACL。

## cron 与定时任务

```bash
ls -l /etc/crontab /etc/cron.d /etc/cron.daily
crontab -l
```

实测（`run_k2.txt:131-146`）：`/etc/crontab` 1042 字节 `root:root`；`/etc/cron.d` 下 7 个文件：`e2scrub_all`、`geoipupdate`、`john`、`ntpsec`、`php`、`sysstat`、`tiger`（均 `root:root 644`）；`/etc/cron.daily` 有 `apache2`；root 的 `crontab -l` 返回 `no crontab for root`。

## 全盘 world-writable 的复核

```bash
ls -l $(find /etc/systemd /etc/pam.d /etc/cron.d -perm -0002 2>/dev/null) 2>/dev/null
```

实测（`run_k3.txt:21-32`）：`world_writable_count=181` 中关于 systemd 的条目都是 `*.wants/*.socket` 之类的符号链接（指向 `/lib/systemd/system/...`），不是可写 unit；真正的文件级可写要在真实文件上确认。

## 失败输出与下一分支

- 「root 可写」≠ 提权：必须用目标普通用户复核 `test -w`/`-writable`，或看 `ls -l` 的属主与组。
- WSL 里 `systemctl` 可能被 systemd 未接管而报 `System has not been booted with systemd as init system`；本机 systemd 已运行，定时器列表正常（`run_k2.txt:107-116`）。
- `crontab -l` 有 `no crontab` 提示：确认当前是哪个用户，以及 `cron` 服务是否运行。
- 若发现普通用户可写 unit/PAM/cron，再按授权范围做修改验证；本批只做只读检查，未改任何文件。

## 对应检测观测

- 修改 `/etc/systemd/system`、`/etc/pam.d`、`/etc/cron.d` 会触发文件完整性告警（AIDE/audit，本 WSL 无 auditd）。
- PAM 异常会导致登录失败/后门登录；`/var/log/auth.log` 记录 pam_unix 会话（`run_k3.txt:99-100`）。

## 相关

- 同一批次：[Linux权限枚举.md](Linux权限枚举.md)、[Linux内核与容器.md](Linux内核与容器.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- systemd、PAM、cronie（Kali 2026.3 预装）；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_k2.txt`、`run_k3.txt`（本地，被 `.gitignore` 忽略）。
