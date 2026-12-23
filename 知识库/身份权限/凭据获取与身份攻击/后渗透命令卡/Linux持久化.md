# Linux 权限维持机制核对（R-POST-17）

服务：Linux systemd、cron、shell 启动与动态链接器 ｜ 端口：22/tcp（SSH 可选） ｜ 动作：创建并清理 systemd 服务、cron 文件、shell 启动项、ld.so.preload 与 SSH 公钥，核对残留 ｜ 工具：`systemctl`、`cron`、`crontab`、`ssh-keygen`、`cat`、`ls` ｜ 适用系统与版本：Linux（systemd 发行版）；靶场实测 Kali Rolling 2026.3、内核 6.18 ｜ 前提：授权主机；写操作需 root，测试项一律在验证后删除并确认无残留 ｜ 占位符：`<UNIT_NAME>`、`<KEY_PATH>` ｜ 证据状态：靶场实测

## systemd 与 cron

`systemctl is-system-running; systemctl list-timers --all --no-legend | head -5`
条件：确认 systemd 运行并列出定时器基线时使用。
作用：`running` 表示 systemd 正常；定时器列表展示下次触发与上次执行时间。
`systemctl enable <UNIT_NAME>.service; systemctl is-enabled <UNIT_NAME>.service`
条件：启用自定义 unit 并验证其开机自启状态时使用。
作用：enable 会在 `multi-user.target.wants` 创建符号链接，`is-enabled` 输出 `enabled`；需要已存在 unit 文件。
`systemctl disable <UNIT_NAME>.service; rm -f /etc/systemd/system/<UNIT_NAME>.service; systemctl daemon-reload`
条件：卸载测试 unit 并重载配置时使用。
作用：先 disable 删除 wants 链接，再删 unit 文件并 daemon-reload；之后 `ls` 该文件不存在。
`ls -l /etc/cron.d; echo "* * * * * /bin/true" > /etc/cron.d/rposttest`
条件：查看系统 cron 目录并验证可写入情况时使用。
作用：cron.d 文件由 root 拥有；写入后 `ls -l` 显示文件与权限，删除后应消失。
`crontab -l`
条件：查看当前用户 crontab 时使用。
作用：无任务时输出 `no crontab for <user>`，属正常分支。

## Shell 启动与动态链接器

`cp ~/.bashrc /tmp/rpost_bashrc.bak; echo "# rposttest" >> ~/.bashrc; tail -2 ~/.bashrc`
条件：验证用户 shell 启动文件是否可追加内容时使用。
作用：追加后立即备份恢复，避免影响后续交互；恢复用 `cp` 回原文件。
`ls -l /etc/ld.so.preload; printf "/tmp/nonexistent.so\n" > /etc/ld.so.preload; cat /etc/ld.so.preload`
条件：验证动态链接器预加载文件能否被创建时使用。
作用：文件不存在时 `ls` 报 `No such file or directory`；创建后任意动态链接进程都会尝试加载该库并输出 `ERROR: ld.so: object ... cannot be preloaded` 告警。
`rm -f /etc/ld.so.preload`
条件：清理预加载测试文件时使用。
作用：删除后不再有 preload 告警；用 `test -e` 复核不存在。

## SSH 公钥与 PAM

`ssh-keygen -t ed25519 -N "" -f <KEY_PATH>/id_ed25519 -q`
条件：生成用于测试的 SSH 密钥对时使用。
作用：`-N ""` 无口令、`-q` 安静模式；生成私钥与 `.pub`；测试后删除整个目录。
`grep -n "pam_" /etc/pam.d/common-auth | head -5`
条件：核对 PAM 认证栈配置以评估 PAM 修改影响面时使用。
作用：列出 `pam_unix.so`、`pam_deny.so`、`pam_permit.so` 等行；PAM 文件改动影响所有认证，仅限受控测试并立即还原。

## 预期输出与失败分支

- 靶场实测：启用/禁用 unit、写 `/etc/cron.d`、追加 `.bashrc`、创建 `/etc/ld.so.preload` 与生成 SSH 密钥均成功并可清理。
- `/etc/ld.so.preload` 创建后任何命令都可能输出 `ld.so` 告警，须在下一步立即删除。
- 无 root 时上述写操作返回 `Permission denied`；非 systemd 发行版 `systemctl` 不可用。
- `crontab -l` 为空输出 `no crontab for ...`，不代表 cron 服务异常。

## 判读要点

- 维护机制要与检测面成对记录：unit 启用状态、cron 文件、preload 文件、authorized_keys 都有可检查的落地点。
- 与 Windows 维持机制对照见 [Windows持久化](Windows持久化.md)；检测面见 [Linux持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)。
- PAM 与 systemd 机制细节见 [systemd与PAM](../命令卡/提权命令卡/systemd与PAM.md)。

## 对应检测观测

- systemd unit 新增与启用可被文件监控或 `systemctl list-unit-files` 基线比对发现；`authorized_keys` 写入属文件变化。
- execve 与文件访问追踪见 [Linux 审计规则与说明](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)。

## 相关

- 上级索引：[后渗透命令卡 README](README.md)；同批：[后门账户](后门账户.md)、[清理回滚](清理回滚.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场中对应系统工具实测与官方文档核对整理。
