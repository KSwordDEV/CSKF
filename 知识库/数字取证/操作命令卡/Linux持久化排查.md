# Linux 持久化排查（R-DFIR-17）

- 服务：Linux 主机持久化机制（systemd、cron、动态链接器、SSH 密钥、账户与 WebShell） ｜ 端口：— ｜ 动作：只读枚举开机自启、计划任务、注入点、账户、日志与审计状态 ｜ 工具：`systemctl`、`crontab`、`lsmod`、`find`、`getent`、`awk`、`grep` ｜ 适用系统与版本：Linux（systemd 环境，Kali Rolling 2026.3 实测） ｜ 前提：只读查看无需 root，`~/.ssh`、`/etc` 多数文件普通用户可读；`systemctl cat`、修改服务或停用单元需 root ｜ 占位符：`<USER>` ｜ 证据状态：靶场实测

## systemd 服务与定时器

`systemctl list-units --type=service --state=running --no-pager`
条件：查看当前正在运行的服务，建立运行态基线时执行。
作用：`--type=service` 限定服务单元，`--state=running` 只列运行中，`--no-pager` 不分页直接输出。

`systemctl list-unit-files --state=enabled --no-pager`
条件：排查开机自启项时执行。
作用：按 UNIT FILE、STATE、PRESET 三列列出已启用单元，新增的 `.service` 或 `.timer` 是可疑点。

`systemctl list-timers --all --no-pager`
条件：排查比 crontab 更隐蔽的定时任务时执行。
作用：`--all` 包含未激活定时器，输出 NEXT、LEFT、LAST、UNIT、ACTIVATES，可直接看到上次与下次触发时间。

## cron 与定时任务

`crontab -l`
条件：查看当前用户计划任务；`no crontab for <USER>` 表示该用户没有 crontab。
作用：`-l` 列出当前用户 crontab，不修改任何内容。

`ls -l /etc/cron.d /etc/cron.daily /etc/cron.hourly /etc/cron.weekly /etc/cron.monthly`
条件：查看系统级 cron 目录与文件权限、属主和修改时间时执行。
作用：列出各 cron 目录内容，带软件包名的文件多为发行版自带，陌生文件名需展开内容核对。

## 动态链接器与内核模块

`ls -l /etc/ld.so.preload 2>&1`
条件：排查 `ld.so.preload` 注入时执行；文件不存在是正常结果。
作用：`2>&1` 把报错一并输出；文件存在即高风险，其中列出的 `.so` 会被所有进程加载。

`lsmod | head`
条件：快速查看已加载内核模块时执行。
作用：输出 Module、Size、Used by 三列，与硬件不符、命名随机或引用计数异常的模块需查来源。

`cat /proc/modules | wc -l`
条件：需要核对已加载模块数量或统计基线时执行。
作用：`/proc/modules` 是 `lsmod` 的原始数据源，`wc -l` 统计行数即模块数。

## SSH 授权密钥与 shell 启动文件

`ls -la ~/.ssh`
条件：排查入站免密与出站记录时执行。
作用：列出目录全部条目；存在 `authorized_keys` 表示他人可用公钥登录，只有 `known_hosts` 则是本机作为客户端连出过的记录。

`cat ~/.ssh/authorized_keys 2>/dev/null`
条件：确认 `~/.ssh` 存在 `authorized_keys` 后读取其内容。
作用：一次性输出全部授权公钥，`2>/dev/null` 隐藏文件不存在时的报错。

`ls -l ~/.bashrc ~/.profile ~/.bash_profile 2>&1`
条件：对比 shell 启动文件的大小与修改时间时执行。
作用：`2>&1` 保留缺失文件的报错，便于判断哪些启动文件存在。

`grep -nE 'curl|wget|base64|/dev/tcp|http' ~/.bashrc ~/.profile ~/.bash_profile 2>/dev/null`
条件：快速定位启动文件中的下载、外连或编码特征时执行。
作用：`-n` 带行号，`-E` 用扩展正则匹配多个关键字，命中后需展开原文确认。

## SUID、世界可写目录、新近修改的文件

`find / -xdev -perm -4000 -type f -ls 2>/dev/null`
条件：枚举 SUID root 程序并与发行版基线对比时执行。
作用：`-xdev` 不跨文件系统，`-perm -4000` 匹配 SUID 位，`-ls` 输出 inode 与属性，`2>/dev/null` 忽略权限噪声。

`find /tmp /var/tmp /dev/shm -maxdepth 2 -type d -ls 2>/dev/null`
条件：排查世界可写目录下的临时目录或落地文件时执行。
作用：`-maxdepth 2` 限制深度，`-type d` 只看目录，需忽略自身实验目录。

`find /etc /usr/local/bin -maxdepth 2 -mtime -3 -type f -ls 2>/dev/null`
条件：定位攻击时间窗内被改动的系统文件时执行。
作用：`-mtime -3` 筛选最近 3 天内修改的文件，安装软件也会改动这些路径，需与包管理日志交叉确认。

`ls -lt /var/log/apt/history.log /var/log/dpkg.log /var/log/*.log 2>/dev/null | head`
条件：按修改时间翻查包管理与系统日志时执行。
作用：`-lt` 按时间倒序并显示长格式，`head` 只看最新若干项。

## 账户与 WebShell

`getent passwd | tail`
条件：查看账户表末尾是否有新增账户时执行。
作用：`getent passwd` 走系统账户数据库，`tail` 看末尾新增条目，异常 UID 0 或带普通 shell 的账户需立刻核对。

`awk -F: '($3>=1000 || $7 !~ /nologin|false|sync$/) {print $1,$3,$6,$7}' /etc/passwd`
条件：筛出 UID 1000 以上或使用可登录 shell 的账户时执行。
作用：`-F:` 以冒号为分隔符，输出用户名、UID、家目录与 shell，便于快速发现可用登录账户。

`find /var/www /usr/share/nginx /etc/nginx -maxdepth 3 \( -name '*.php' -o -name '*.jsp' -o -name '*.aspx' \) 2>/dev/null`
条件：排查常见 Web 目录下的脚本文件时执行；WebShell 也可能在上传或缓存目录。
作用：`-maxdepth 3` 限制深度，括号内按后缀匹配脚本文件，命中后结合修改时间与文件头判断。

## 审计与日志状态

`systemctl status auditd --no-pager | head -5`
条件：确认审计服务是否运行、能否查到审计记录时执行。
作用：`status` 显示服务状态，`head -5` 截取前几行；`inactive (dead)` 说明没有审计记录可查。

`ls -lt /var/log/*.log /var/log/*/*.log 2>/dev/null | head -10`
条件：查看各日志文件的大小与最后修改时间时执行。
作用：按时间倒序排列，可发现日志被截断、断档或时间异常。

判读：新出现的 `.timer` 或 `.service` 按 `systemctl cat <unit>` 查看实际执行的命令；`/etc/cron.d` 中带软件包名的文件多为发行版自带，可疑的是名字陌生、内容出现 `curl|sh`、写入 `/tmp`、指向 `/dev/shm` 或 base64 解码的条目。`/etc/ld.so.preload` 是常见 rootkit 入口；`lsmod` 中与硬件不符、随机命名或引用计数为负的模块要查来源。`known_hosts` 记录本机主动连过哪些 SSH 目标，`authorized_keys` 才代表他人可连入。SUID 列表与基线对比，多出来的一律可疑。`/etc/passwd` 末尾突然出现 UID 0 或普通 shell 的账户要立刻核对。auditd 为 dead 时 `ausearch`/`aureport` 没有数据；多数日志由 rsyslog 写入 `auth.log`/`cron.log`，看大小与时间是否落在攻击窗口内。

## 预期输出与失败分支

- `ls: cannot access '/etc/ld.so.preload': No such file or directory` → 没有 preload 注入，属正常结果，不是命令出错。
- `find: '/proc/...': Permission denied` 噪声 → 用 `-xdev` 并重定向 `2>/dev/null`，只查根文件系统。
- 没有 root 时 `systemctl cat` 读不到某 unit → 直接读取 `/etc/systemd/system/<unit>` 文件本体。
- `~/.ssh` 里只有 `known_hosts` → 说明没有 SSH 公钥持久化；下一步转向 cron、服务与启动文件。
- 「没发现」不等于干净：上述检查只覆盖用户态文件，内核 rootkit 需另做内存镜像、`/proc/kallsyms` 与基线比对。

## 对应检测观测

- `list-unit-files --state=enabled` 新增的 `*.service`／`*.timer`、`/etc/cron.d` 新文件、`/etc/ld.so.preload` 出现，都是主机 EDR 基线告警项。
- 审计日志里应能看到 `systemctl enable`、`crontab -e`、`authorized_keys` 写入、`chmod u+s` 的进程与父进程链；auditd 未运行时这些记录会缺失。

## 来源与许可

- 命令来自 systemd、procps、GNU findutils、util-linux 与 Kali 实测；项目自行补写，许可 MIT。
