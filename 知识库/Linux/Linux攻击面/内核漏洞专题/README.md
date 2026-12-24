# Linux 内核与本地提权公开漏洞专题（R-AUDIT-32）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 90 行，覆盖 Dirty Pipe、PwnKit、overlayfs、io_uring、nftables 等公开漏洞的版本与补丁条件、触发前提、公开 PoC 与修复核对、隔离复现窗口和检测/取证线索。上游原文归档见 [上游原文/README.md](上游原文/README.md)，逐文件哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**静态摘录**。仅对照固定提交的内核/polkit 源码与 linux-exploit-suggester 版本表摘录字段、版本范围和修复形态；未编译内核、未运行任何 PoC 或版本匹配脚本，未做实机提权验证。所有可复现步骤仅在隔离授权靶场的快照内按「写卡时核对」补齐，不针对真实第三方部署执行。

## 1. 版本与补丁条件（公开版本表口径）

下表 `Reqs` 与 `Tags` 摘自 [linux-exploit-suggester.sh](上游原文/linux-exploit-suggester/linux-exploit-suggester.sh) 的公开条目，仅作**版本初筛线索**，不能替代发行版安全公告与已装内核包的补丁号核对：

| 漏洞 | CVE | 上游版本条件摘录 | 触发前提 | 修复核对要点 |
| --- | --- | --- | --- | --- |
| Dirty Pipe | CVE-2022-0847 | 第 958–960 行 `Reqs: pkg=linux-kernel,ver>=5.8,ver<=5.16.11`，`Tags: ubuntu=(20.04\|21.04),debian=11` | 对可读文件的管道 splice/write 组合；需本地用户上下文 | 核对发行版内核包是否已含 `pipe_buffer.flags` 清零修复；继续见 2.1 |
| PwnKit | CVE-2021-4034 | 第 1594–1596 行 `Reqs: pkg=polkit\|policykit-1,ver<=0.105-31` | 本地用户调用 SUID 程序 `pkexec`；依赖 polkit 版本 | 核对 `pkexec` 是否含 `argc<1` 守卫；继续见 2.2 |
| overlayfs（Ubuntu 提权） | CVE-2021-3493 | 第 932–938 行 `Reqs: pkg=linux-kernel,ver>=3.13,ver<5.14,x86_64`，`Tags: ubuntu=(14.04\|...\|20.10)`，`Comments: Only Ubuntu is affected.` | Ubuntu 内核 overlayfs 用户命名空间能力检查缺陷 | 发行版补丁号「写卡时核对」；见 2.3 |
| overlayfs（SUID 走私） | CVE-2023-0386 | 第 1009–1015 行 `Reqs: pkg=linux-kernel,ver>=5.11,ver<=6.2,CONFIG_USER_NS=y,sysctl:kernel.unprivileged_userns_clone==1` | 需非特权用户命名空间与 `copy_up` 能力映射条件 | 核对 `CONFIG_USER_NS`、`kernel.unprivileged_userns_clone` 与厂商补丁；见 2.3 |
| nftables UAF | CVE-2022-2586 / CVE-2022-32250 | 第 984–990 行 `ver>=3.16,CONFIG_USER_NS=y,sysctl:kernel.unprivileged_userns_clone==1`；第 996–1003 行 `ver<5.18.1` 且同样需要用户命名空间与 `CAP_NET_ADMIN` | 用户命名空间 + netfilter 表/集对象操作 | 核对 `nf_tables_api.c` 对应补丁与用户命名空间开关；见 2.5 |
| io_uring 本地提权类 | 具体 CVE 与版本 | 上游版本表未收录 io_uring 条目，具体 CVE/受影响构建号「写卡时核对」 | 依赖 `io_uring_setup` 可用性与具体内核构建的注册/释放路径 | 核对 `io_uring/io_uring.c` 对应补丁与 `io_uring_disabled` 策略；见 2.4 |

## 2. 机制与材料拆解

### 2.1 Dirty Pipe：`fs/pipe.c` 的页缓冲合并标志

上游 [fs/pipe.c](上游原文/torvalds-linux/fs/pipe.c) 第 525–528 行与第 587 行：

> `struct pipe_buffer *buf = pipe_buf(pipe, head - 1);`
> `if ((buf->flags & PIPE_BUF_FLAG_CAN_MERGE) && ...`
> `buf->flags = PIPE_BUF_FLAG_CAN_MERGE;`

Dirty Pipe 的根因是部分 `sendfile`/`splice` 来源页缓冲保留了 `PIPE_BUF_FLAG_CAN_MERGE`，使后续 `write` 可合并写入只读页缓存页。修复核对看两个点：一是 `copy_page_to_iter_pipe`/`push_pipe` 路径是否显式清零 `flags` 后再按条件设置，二是发行版内核包版本是否高于 2.1 表列上界并含对应补丁。修复形态的具体行号随内核版本变化，写卡时按目标内核构建核对。

### 2.2 PwnKit：`pkexec.c` 的 `argc` 守卫

上游 [src/programs/pkexec.c](上游原文/polkit/src/programs/pkexec.c) 第 562–568 行：

> `/*`
> ` * If 'pkexec' is called THIS wrong, someone's probably evil-doing. Don't be nice, just bail out.`
> ` */`
> `if (argc<1)`
> `  {`
> `    exit(127);`
> `  }`

CVE-2021-4034 源于 `argv[0]` 为空（`argc==0`）导致参数与环境变量偏移错位，`validate_environment_variable()`（同文件第 451–486 行）对可疑环境变量内容的过滤在这一错位下不可靠。修复核对以 `if (argc<1)` 守卫与发行版 `policykit-1`/`polkit` 包版本为准；此处只摘录修复形态，不给出触发载荷。

### 2.3 overlayfs：`super.c` 与 `copy_up.c`

上游 [fs/overlayfs/super.c](上游原文/torvalds-linux/fs/overlayfs/super.c) 承载 overlayfs 挂载选项与能力/用户命名空间校验，`fs/overlayfs/copy_up.c` 承载从下层向上层复制文件与元数据的路径。CVE-2023-0386 属于具备 `CONFIG_USER_NS=y` 与 `kernel.unprivileged_userns_clone=1` 时的 SUID 文件上拷问题；CVE-2021-3493 则是 Ubuntu 内核对 overlayfs 用户命名空间能力检查的发行版特定缺陷。两者触发前提不同，不能仅凭内核主版本号合并判断；挂载选项（`userxattr`、`nosuid`、`nodev`）、用户命名空间限制与发行版补丁需逐项核对。

### 2.4 io_uring：`io_uring.c` 的提交与注册路径

上游 [io_uring/io_uring.c](上游原文/torvalds-linux/io_uring/io_uring.c) 实现 `IORING_*` 操作分发、固定缓冲/文件注册与提交队列处理。io_uring 类本地提权漏洞常与注册/释放对象的生命周期、内存固定与 `io_uring` 文件描述符传递有关；具体 CVE、受影响构建号与补丁条件「写卡时核对」。审计时先确认 `io_uring_setup` 是否允许普通用户调用（部分发行版通过 `io_uring_disabled` 或 seccomp 策略限制），再对照发行版安全公告核对补丁。

### 2.5 nftables：`nf_tables_api.c` 的对象管理路径

上游 [net/netfilter/nf_tables_api.c](上游原文/torvalds-linux/net/netfilter/nf_tables_api.c) 处理 netlink 消息 `NFT_MSG_NEWTABLE`/`NFT_MSG_NEWSET`/`NFT_MSG_NEWOBJ` 等表、链、集与对象生命周期。CVE-2022-2586 与 CVE-2022-32250 的公开前提均要求非特权用户命名空间与 `kernel.unprivileged_userns_clone=1` 以获得 `CAP_NET_ADMIN`（见 2.1 表）。因此关闭非特权用户命名空间或限制 `CAP_NET_ADMIN` 可缩小暴露面；补丁与版本仍以发行版公告为准。

### 2.6 公开 PoC 与修复核对口径

`linux-exploit-suggester.sh` 的 `EXPLOITS` / `EXPLOITS_USERSPACE` 数组为公开 PoC 索引（含 `analysis-url`、`src-url`、`exploit-db` 字段），本库**只摘录版本条件与前提，不复制 PoC 源码、不执行下载或编译**。修复核对的最小证据链为：内核 `uname -r` / 发行版包版本 → 安全公告中的修复版本 → 配置开关（`CONFIG_USER_NS`、`kernel.unprivileged_userns_clone`、`io_uring_disabled`）→ 补丁后复测版本与告警是否消失。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 非特权用户命名空间创建 + 挂载/上拷组合 | `auditd` `SYSCALL` 的 `clone`/`unshare`（`CLONE_NEWUSER`）、`mount`、`copy_file_range`/`splice`；`proc` 的 `CapEff` 变化 | 容器运行时、浏览器沙箱、Flatpak 与测试工具频繁使用用户命名空间；需按进程与父进程基线收敛 | T1068（利用提权）；其他子技术「写卡时核对」 |
| `pkexec` 异常调用与环境变量注入 | `auditd` `EXECVE` 中 `comm=pkexec`、`argc` 与环境变量异常；Sysmon for Linux EID 1；polkit 授权日志中 `org.freedesktop.policykit.exec` 失败/成功记录 | 合法桌面管理授权会调用 `pkexec`；关注非交互 shell 启动、空 `argv[0]` 与异常 `LD_*` 变量 | T1068 |
| netlink nftables 对象操作密集 | `auditd` `NETFILTER_CFG`（表/链/集变更）、`SYSCALL` `socket(AF_NETLINK, NETLINK_NETFILTER)` 与 `CAP_NET_ADMIN` 使用 | 防火墙管理工具（nft/iptables-nft）、容器网络插件会产生同类事件；按进程白名单排除 | T1068 |
| io_uring 非预期启用 | `auditd` `SYSCALL` `io_uring_setup`、进程 `CapEff` 与可执行文件路径 | 高性能数据库与存储引擎可能合法使用 io_uring；按资产白名单核对 | 写卡时核对 |
| 提权后的身份变化 | `auditd` `SYSCALL` `setuid`/`setgid`/`setresuid` 成功且 `uid=0`；`USER_AUTH` / `USER_ROLE_CHANGE`；`auth.log` 中 `sudo`/`su` 记录 | 管理员日常 `sudo` 与自动化运维为常态；须与前置异常 syscall 关联 | 写卡时核对 |

隔离复现窗口与核对清单：

- [ ] 仅使用一次性快照的隔离靶场（无生产凭据、无出网、内核与 polkit 版本明确记录）；复现前记录 `uname -r`、发行版包版本、`CONFIG_USER_NS`、`kernel.unprivileged_userns_clone`、`io_uring_disabled`。
- [ ] 在靶场开启 `auditd` 与 `eBPF` 观测，核对上表字段是否落盘；不把版本匹配脚本输出当作实测成功证据。
- [ ] 核对补丁后版本与开关恢复情况，复验告警消失并销毁快照；本文不记录任何真实 PoC 执行命令或输出。
- [ ] 证据状态区分：版本表为 `静态摘录`，任何靶场执行结果须另行按规范标注 `靶场实测`，不得互换。

## 4. 来源与许可

- 来源项目与固定提交（取得时间均为 2026-12-24）：
  - `torvalds/linux`，<https://github.com/torvalds/linux>，提交 `902b6b938e50b59e47d86d701f9ad36f24d57a48`，许可 GPL-2.0 WITH Linux-syscall-note（`COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note`），库内 [上游原文/torvalds-linux/](上游原文/torvalds-linux/)。
  - `polkit-org/polkit`，<https://github.com/polkit-org/polkit>，提交 `d19a62d5f94add1beb325fe29e5fba4fb5e9f126`，许可 LGPL-2.0-or-later（`COPYING`），库内 [上游原文/polkit/](上游原文/polkit/)。
  - `mzet-/linux-exploit-suggester`，<https://github.com/mzet-/linux-exploit-suggester>，提交 `ac83741d8fd315ad5b3aae0cb3c32a715edee76a`，许可 GPL-3.0（`LICENSE`），库内 [上游原文/linux-exploit-suggester/](上游原文/linux-exploit-suggester/)。
- 许可边界：三者均为 GPL/LGPL 系列非 MIT 许可，**独立归档，不并入自写 MIT 内容**；原文许可证与版权声明原样保留。本文中文补写为项目原创、采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- 适用条件：仅作版本条件、触发前提与检测/取证线索的静态核对；具体补丁号、CVE 归属与 io_uring 版本范围「写卡时核对」，不提供可执行攻击步骤。
- 证据状态：**静态摘录**（无编译、无 PoC 运行、无靶场实测输出）。
