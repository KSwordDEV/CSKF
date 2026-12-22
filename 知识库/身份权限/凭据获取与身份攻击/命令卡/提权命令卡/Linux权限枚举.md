# Linux 权限枚举（R-CRD-06）

- 服务：Linux 本地权限配置（sudo 规则、SUID/SGID、文件能力、可写目录） ｜ 端口：— ｜ 动作：只读枚举 sudo 规则、SUID/SGID 文件、文件能力与世界可写路径线索 ｜ 工具：`sudo`、`find`、`getcap`、`ls`、`grep` ｜ 适用系统与版本：Kali Rolling（内核 6.x）及其他 Debian 系 Linux ｜ 前提：授权范围内；只读检查，不执行任何提权利用；sudo 结果与能力集应以目标低权用户身份复核 ｜ 占位符：— ｜ 证据状态：靶场实测

## sudo 规则

`sudo -n -l 2>&1`
条件：以目标用户身份非交互列出其 sudo 授权规则时使用；`-n` 避免等待口令输入。
作用：`-n` 不提示口令，需口令时报 `sudo: a password is required`（记为「需要口令」而非「无权限」）；`-l` 列出可切换的用户与可执行命令。以 root 执行时显示 `(ALL : ALL) ALL`，不能说明普通用户的规则。
`ls -l /etc/sudoers /etc/sudoers.d`
条件：查看 sudoers 主文件与 drop-in 目录的权限、属主与文件清单时使用。
作用：`/etc/sudoers` 通常为 `-r--r----- root:root`；`/etc/sudoers.d/` 下每个文件是一组规则，文件名常对应授权对象，内容需 root 读取。
`grep -rv '^#' /etc/sudoers.d 2>/dev/null`
条件：以 root 读取 `/etc/sudoers.d` 下规则内容并去注释时使用。
作用：`-r` 递归、`-v '^#'` 排除注释行；关注 `NOPASSWD:`、`(ALL:ALL)`、`ALL` 以及指向可写脚本的规则，这类规则允许对应主体无需口令提权。

## SUID 与 SGID

`find / -xdev -perm -4000 -type f 2>/dev/null | sort`
条件：枚举根文件系统上带 SUID 位的普通文件时使用；`-xdev` 不跨挂载点、`sort` 输出有序清单。
作用：`-perm -4000` 匹配设置 SUID 位的文件，`-type f` 只看普通文件；每个结果要结合属主、版本与是否允许低权用户传参判断能否提权。Kali 自带若干实验性工具（如 `kismet_cap_*`、`rsh-redone-*`、`ksu.mit` 等）虽带 SUID，不直接等同可利用。
`find / -xdev -perm -2000 -type f 2>/dev/null | sort`
条件：枚举带 SGID 位的普通文件时使用。
作用：`-perm -2000` 匹配设置 SGID 位；重点看属组为 `shadow`、`disk`、`docker`、`sudo` 等高权组的文件，普通用户可利用读写相应资源。

## 文件能力（getcap）

`getcap -r / 2>/dev/null`
条件：枚举带 Linux 文件能力（file capabilities）的可执行文件时使用。
作用：`-r` 递归，`2>/dev/null` 抑制无权限目录报错；输出 `路径 cap_xxx=ep`。`cap_setuid`、`cap_setgid`、`cap_dac_read_search`、`cap_sys_admin` 等是高风险能力；`cap_net_raw`、`cap_net_admin`、`cap_net_bind_service` 常见于抓包、nmap、时钟同步等工具，通常不构成直接提权。

## 全盘可写路径的误报

`find / -xdev -perm -0002 \( -type f -o -type l \) 2>/dev/null | head -50`
条件：查找其他用户可写（world-writable）的文件或符号链接，作为可写面线索时使用。
作用：`-perm -0002` 匹配其他用户可写，`\( -type f -o -type l \)` 限定普通文件或符号链接。结果里大量 `*.wants/*.socket`、`*.service` 是 systemd 的符号链接，不能据此判「任意文件覆盖提权」，要逐个 `ls -l` 看真实目标与权限位。

## 预期输出与失败分支

- `sudo -n -l` 报 `a password is required`：记「需口令」，不是无权限；root 视角看不到普通用户的规则，需以普通用户复核。
- 普通用户 `find /` 出现大量 `Permission denied`：已被 `2>/dev/null` 抑制；`-xdev` 防止跨挂载扫入 `/mnt`、`/media`。
- 发现 SUID 后不要直接运行利用：先 `--version` 核对版本与补丁状态，再决定是否在隔离靶场测试。
- `getcap` 结果全是网络类能力（如 `cap_net_raw`、`cap_net_admin`、`cap_net_bind_service`）时通常不构成直接提权；`cap_setuid`/`cap_dac_read_search` 等才应重点关注。
- 世界可写结果多为链接或固定目录：以真实文件的属主、父目录权限和是否被服务/定时任务引用为准。
- 提权路线还看 [systemd与PAM.md](systemd与PAM.md) 与 [Linux内核与容器.md](Linux内核与容器.md)。

## 对应检测观测

- 批量 `find / -perm -4000`、`getcap -r /` 造成大规模文件遍历，可由 fanotify/audit 观测（需相应子系统）。
- `/etc/sudoers*` 变更需 root 写入，可由文件完整性监控发现；`/var/log/auth.log` 记录 sudo 命令使用。
- 低权用户在 `sudo -n -l` 之后紧接敏感命令或 SUID 程序调用，是定位实际提权动作的关联点。

## 相关

- 同一批次：[Linux本地凭据.md](../凭据命令卡/Linux本地凭据.md)、[systemd与PAM.md](systemd与PAM.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- `find`、`getcap`（libcap）、`sudo`（Kali 预装，许可按各自上游仓库）；项目自行补写，MIT 许可。
- 卡片只记录只读检查命令与判读，不含单机清单与输出日志。
