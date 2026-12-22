# Linux 主机基础信息查询（R-REC-11）

- 服务：本机 Linux 主机（本地枚举） ｜ 端口：— ｜ 动作：采集系统、账户与权限、服务进程、挂载、网络与监听信息 ｜ 工具：`uname`、`cat`、`who`、`date`、`id`、`grep`、`sudo`、`systemctl`、`ps`、`findmnt`、`df`、`ip`、`ss` ｜ 适用系统与版本：Linux（Kali GNU/Linux Rolling 2026.x，内核 6.x，systemd 环境） ｜ 前提：本机普通用户权限；`sudo` 需口令时只记录，不尝试提权 ｜ 占位符：无（本机执行） ｜ 证据状态：靶场实测

## 系统、内核与启动时间

`uname -a`
条件：开始枚举前确认内核版本与架构时使用。
作用：输出内核版本、构建信息、架构（x86_64/aarch64）。
`cat /etc/os-release`
条件：需要识别发行版与版本号时使用。
作用：输出 `PRETTY_NAME`、`VERSION_ID`、`VERSION_CODENAME` 等字段。
`who -b`
条件：需要最近启动时间、且精简环境没有 `last` 时使用。
作用：读取 utmp 给出 system boot 时间；容器或部分虚拟环境下可能为空。
`date -u +%Y-%m-%dT%H:%M:%SZ`
条件：统一用 UTC 记录时间、便于与日志对齐时使用。
作用：`-u` 输出 UTC，`+` 后为 ISO 8601 格式串。
`date +%Z%z`
条件：需要记录本地时区名称与偏移时使用。
作用：输出如 `UTC+0000` 的时区缩写与偏移。

## 账户、组与权限

`id`
条件：确认当前 uid/gid 与附加组时使用。
作用：输出 `uid=... gid=... groups=...`，附加组里出现 `sudo`、`docker`、`adm` 等决定后续可读范围。
`who`
条件：查看当前登录会话与来源终端时使用。
作用：列出已登录用户、终端与登录时间。
`grep -E ':(0|1000):' /etc/passwd`
条件：快速定位 root 与首个普通用户账号时使用。
作用：匹配 uid 或 gid 为 0/1000 的行，查看家目录与登录 shell。
`grep -E '^(sudo|adm|docker|root)' /etc/group | head -5`
条件：查看关键组及成员时使用。
作用：按行首匹配组名，`head -5` 限制输出；`docker` 组为空说明当前用户无 Docker socket 访问权。
`sudo -n -l 2>&1 | head -5`
条件：探测当前用户是否可免密 sudo 时使用（仅探测，不做提权）。
作用：`-n` 非交互，需口令时输出 `sudo: a password is required`；`-l` 列出可执行命令；`2>&1` 合并 stderr。

## 服务、进程与挂载

`systemctl list-units --type=service --state=running --no-pager | head -15`
条件：systemd 环境下查看运行中的服务单元时使用。
作用：`--type=service`、`--state=running` 过滤，`--no-pager` 不分页。
`ps -eo pid,user,comm --sort=pid | head -30`
条件：需要按 PID 顺序看进程与所属用户时使用。
作用：`-eo` 自定义列，`--sort=pid` 排序；`comm` 只显示进程名。
`findmnt -rno TARGET,SOURCE,FSTYPE | head -20`
条件：需要列出挂载点、来源设备与文件系统类型时使用。
作用：`-r` raw 输出、`-n` 去表头、`-o` 选列。
`df -h / /tmp`
条件：确认根与临时目录剩余空间（判断能否落地文件）时使用。
作用：`-h` 人类可读容量。

## 网络与监听

`ip -br addr`
条件：快速查看接口与地址时使用。
作用：`-br` 简要输出，一接口一行，含 `UP`/`UNKNOWN` 状态与 IPv4/IPv6。
`ip route`
条件：查看默认网关与直连网段时使用。
作用：输出 `default via ... dev ...` 与 `scope link` 路由。
`cat /etc/resolv.conf`
条件：确认 DNS 服务器与搜索域时使用。
作用：查看 `nameserver`、`search` 行；部分虚拟化环境由宿主自动生成。
`ss -tuln | head -20`
条件：列出 TCP/UDP 监听端口时使用。
作用：`-t` TCP、`-u` UDP、`-l` 监听、`-n` 不解析服务名；`UNCONN` 为 UDP 监听。

判读：运行中的 systemd 单元、`ps` 进程、`findmnt` 挂载与 `df` 用量共同构成主机基线；容器/WSL 等虚拟化环境常出现额外挂载（如 `/init`、`binfmt_misc`），按环境识别，不要当成业务挂载。`ss -tuln` 中只列出少量服务属正常，异常监听才是重点。Docker socket 存在但当前用户不在 `docker` 组时，`docker ps` 报 `permission denied ... /var/run/docker.sock`，应记录为权限前提。

## 预期输出与失败分支

- `sudo -n -l` → `a password is required`：没有免密 sudo；记录为「属于 sudo 组但需口令」，不要贸然尝试口令。
- `/proc/<PID>/environ` 被 `Permission denied`：读取其他用户的进程环境变量需要相应权限（root 或同 uid）。
- `last` 未安装：用 `who -b` 或 `journalctl --list-boots` 替代；WSL 里 `utmp/wtmp` 信息通常也不完整。
- `systemctl` 在容器中常报 `not booted with systemd`：说明不是 systemd 环境，换 `ps`/`service`/`/proc` 视角。

## 对应检测观测

- `whoami`/`id`/`uname`/`ps`/`ss`/`mount` 的连续枚举属于典型 Linux 主机侦察；`/var/log/auth.log` 会记录 `sudo -l` 尝试（包括失败）。
- 监听端口变化可由 `ss`/`netstat` 查出，也可对照防火墙/流量日志。
- WSL 环境下 `/etc/resolv.conf` 自动生成、`eth0` 为 NAT 网段，这是 WSL 特有形态，不要误判为容器网络。

## 来源与许可

- Kali Rolling 2026.x 内置工具实测；项目自行补写，许可 MIT。
