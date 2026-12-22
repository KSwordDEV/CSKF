# systemd、PAM 与 cron 配置检查（R-CRD-07）

- 服务：systemd、PAM 与 cron 配置 ｜ 端口：— ｜ 动作：检查 unit/定时器、PAM 配置、cron 文件的属主与可写性，并复核世界可写条目 ｜ 工具：`find`、`systemctl`、`ls`、`crontab` ｜ 适用系统与版本：Kali Rolling（内核 6.x，systemd 运行中）及其他 systemd 发行版 ｜ 前提：授权范围内；只读检查，不修改任何 unit/PAM/cron 文件；可写性应以目标低权用户身份复核 ｜ 占位符：— ｜ 证据状态：靶场实测

## systemd unit 与配置的可写面

`find /etc/systemd /usr/lib/systemd -type f -writable 2>/dev/null`
条件：查找当前身份可写的 systemd unit 与配置文件时使用；以低权用户执行才有提权判读意义。
作用：`-writable` 按执行命令的进程身份判断写权限；root 下会列出所有 root 可写的配置（如 `journald.conf`、`logind.conf`、`system.conf`、各 `systemd-*.service.d/override.conf`），这些不代表普通用户可改。
`systemctl list-timers --all --no-pager`
条件：列出所有定时器及其下次触发时间、对应 unit 时使用；只读。
作用：`--all` 包含未激活的定时器，`--no-pager` 不分页；关注以 root 运行且执行脚本位于可写目录的定时器（`systemd-tmpfiles-clean`、`logrotate`、`apt-daily*`、`fstrim`、`man-db` 等为常见系统定时器）。

## PAM 配置

`ls -l /etc/pam.d`
条件：查看 PAM 配置文件权限与属主时使用。
作用：Debian 系下多为 `-rw-r--r-- root:root`；某个 PAM 文件被非 root 写或替换，才可能被用于绕过认证或植入后门。
`find /etc/pam.d -type f -writable 2>/dev/null`
条件：查找当前身份可写的 PAM 配置时使用。
作用：普通用户下应为空；root 下列出的是 root 自己可写的文件（如 `common-session-noninteractive`、`passwd`、`runuser-l`、`lightdm-greeter` 等），不能据此判断低权用户可改。

## cron 与定时任务

`ls -l /etc/crontab /etc/cron.d /etc/cron.daily`
条件：查看系统级 cron 文件/目录的属主、权限与条目时使用。
作用：正常为 `root:root`、组与其他不可写；系统包安装的目录多含 `apt`、`dpkg`、`man-db`、`sysstat`、`logrotate` 等任务；若出现非 root 属主或组/其他可写，则可能被用于以 root 执行命令。
`crontab -l`
条件：查看某个用户自己的 crontab 时使用；需分别以 root 与目标用户执行。
作用：无任务时输出 `no crontab for <user>`；root 的 crontab 与 `/etc/cron.d`、`/etc/crontab` 是不同入口，应分别检查。

## 全盘 world-writable 的复核

`ls -l $(find /etc/systemd /etc/pam.d /etc/cron.d -perm -0002 2>/dev/null) 2>/dev/null`
条件：复核这些目录下世界可写条目的真实类型与权限时使用。
作用：`-perm -0002` 找出其他用户可写的条目，再用 `-l` 看属性；大量结果其实是 `*.wants/*.socket` 符号链接（指向 `/lib/systemd/system/` 下的 unit），不是可写文件。只有真实文件的属主与权限才是判定依据。

## 预期输出与失败分支

- 「root 可写」≠ 提权：必须用目标普通用户复核 `test -w`/`find -writable`，或看 `ls -l` 的属主与组、ACL。
- 容器或未以 systemd 为 PID 1 的环境，`systemctl` 报 `System has not been booted with systemd as init system (PID 1). Can't operate.`，属环境限制；直读 `/etc/systemd` 文件仍可做权限检查。
- `crontab -l` 输出 `no crontab for <user>`：该用户没有任务，不是 crontab 命令异常；确认当前用户及 cron 服务是否运行。
- `systemctl list-timers` 列出 8 个左右系统定时器属最小化安装常态，判定重点在触发路径是否可写，而非数量。
- 若发现普通用户可写 unit/PAM/cron，再按授权范围在隔离环境做修改验证；本卡只做只读检查。

## 对应检测观测

- 修改 `/etc/systemd/system`、`/etc/pam.d`、`/etc/cron.d` 会触发文件完整性告警（AIDE/audit，需相应子系统）。
- PAM 异常可导致登录失败或后门登录；`/var/log/auth.log` 记录 `pam_unix` 会话。
- 新增的 systemd unit、定时器或 cron 条目应作为主机基线偏离项比对；无该日志时以文件完整性监控替代。

## 相关

- 同一批次：[Linux权限枚举.md](Linux权限枚举.md)、[Linux内核与容器.md](Linux内核与容器.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- systemd、PAM、cron（发行版预装，许可按各自上游仓库）；项目自行补写，MIT 许可。
- 卡片只保留只读检查命令与判读，不含单机文件清单与输出记录。
