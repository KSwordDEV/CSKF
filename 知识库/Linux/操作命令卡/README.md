# Linux 操作命令卡（R-LDIAG）

本目录把 [RED-HANDOFF](../../../RED-HANDOFF.md) 第二十五节「命令卡：Linux 主机诊断与运维」的 15 条任务（R-LDIAG-01 至 R-LDIAG-15）落成完整可复制语句。命令统一用占位符（`<PID>`、`<FILE>`、`<PATH>`、`<LOG>` 等），不写真实目标或真实凭据；参数释义写在语句行内注释，具体选项以工具自身的 `--help`/man 为准。

## 证据状态与靶场说明

- 本批卡片在 Kali GNU/Linux Rolling 2026.3（WSL2，内核 6.18.33.2-microsoft-standard-WSL2）主场执行，原始输出保存在 `work/redteam/lab-20261225/raw1.txt`–`raw11.txt`（本地，被 `.gitignore` 忽略）。所有操作均在本地或 `/tmp/lab-20261225` 内完成，未访问外部系统。
- 靶场内容：进程/端口/文件描述符诊断（含临时监听 `127.0.0.1:18080`）、strace/ltrace 演示程序 `lt_demo`、systemd unit 与 journal 查询、日志文本与 JSONL 样例文件、与临时挂载/ACL/CAP 实验、sysctl 读写、命名空间隔离、dpkg 完整性对比。
- WSL 环境限制（影响证据状态）：
  - `kernel.yama.ptrace_scope = 1`，非 root 无法 `strace -p`/`ltrace -p` attach，非 root `nsenter`、`unshare -u/-m`、`mount`、`setcap` 均被拒；以 root 执行时全部成功（已在对应卡片给出差异）。
  - auditd 4.2.1 在 WSL 内建内核下可用但内核审计子系统不可用：`auditctl -w` 返回 `Operation not permitted`，`/var/log/audit` 无日志，`ausearch` 输出 `<no matches>`；卡内明确区分了「命令可用」与「内核支持情况」。
  - `perf`、`bpftrace` 未预装（apt 有候选）；`/sys/kernel/tracing` 为 root-only；`at`/`atq` 未安装；`/usr/bin/time` 缺失。
  - 容器运行时（containerd/docker daemon）未启动，`ctr`/`crictl`/`docker` 仅验证到 socket 连接失败路径。

## 实测得到的判读要点

- `strace` 的输出默认含 `execve` 与 `+++ exited with N +++`；`-f` 才能跟随子进程，否则多线程/多进程程序只看到父进程。`strace -c` 给出调用次数与错误数，是快速定位失败类系统调用的方法（实测 `openat` 35 次调用中 14 次 errors）。
- `strace -p` 被拒时输出 `strace: attach: ptrace(PTRACE_SEIZE, ...): Operation not permitted` 并提示 `sysctl kernel.yama.ptrace_scope = 1 may be restricting this attach`；这是主机加固状态，不是工具故障。
- `ltrace` 区分库调用与系统调用：`-S` 同时显示 `@SYS` 行；静态链接程序 `ldd` 报 `not a dynamic executable`，`LD_DEBUG=libs` 显示库搜索路径，`LD_DEBUG=statistics` 用周期数给出加载耗时。
- 进程/端口关联用 `ss -tulpn` 比 `netstat` 更准，`users:(("…",pid=…,fd=…))` 直接给出 PID；`lsof -nP -i` 的 `-n` 避免反向 DNS 解析阻塞、`-P` 关闭端口名解析。
- `systemctl status` 显示 unit 的 `Loaded`(`enabled`/`disabled`) 与 `Active` 两个维度，二者独立；`journalctl -u <unit>` 在 unit 从未启动时输出 `-- No entries --` 属正常。`systemctl show` 看 `FragmentPath`、`NeedDaemonReload`、`MainPID`、`ExecStart`。
- WSL 里 `systemctl` 可用（systemd 为 PID1），但大量已有 unit 被 `-> /dev/null` 掩码。
- 文本流水线的“按 IP 统计”必须 `awk | sort | uniq -c | sort -nr` 串起来；单用 `grep -c` 只得到命中行数。`jq` 遇到非 JSON 行报 `parse error: Invalid numeric literal`，输入要先 `head -1` 确认格式。
- `df -h` 与 `df -i` 分开看：inode 耗尽同样会报磁盘满；`du` 看不到已删除但被进程持有句柄的文件，需 `lsof +L1`。
- `getcap` 无输出且 rc=0 表示文件没有 capability，不能当错误；加 capability 需要 root 且文件系统支持；已有系统能力示例 `/usr/bin/fping cap_net_raw=ep`。
- `sysctl` 读取可少量输出，`-a` 在 WSL 共 1295 项；非 root 写返回 `permission denied on key`，值越界（如 `kernel.pid_max` 过大）以 root 也报 `Invalid argument`。持久化应新增 `/etc/sysctl.d/99-*.conf`，不要改 `/usr/lib/sysctl.d` 出厂文件。
- 非 root 下 `unshare -Ur id` 能得到 `uid=0(root)`（用户命名空间），但 `unshare -u/-m` 与 `nsenter` 仍需 root；`ip netns add` 同样需要 root。容器运行时 socket 不存在时 `ctr`/`crictl` 的报错是环境判断依据，不是命令错误。
- usrmerge 环境下 `dpkg -S /bin/ls` 找不到，要查 `/usr/bin/ls`；`dpkg -V`/`debsums -s` 无输出+rc=0 表示一致；`debsums` 全量校验很慢，应指定包。

## 命令卡索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-LDIAG-01 | [strace.md](strace.md) | `strace` 跟踪系统调用、`-f`、`-e trace=`、`-c` 统计、attach 权限与失败输出 | 靶场实测 |
| R-LDIAG-02 | [ltrace与动态库.md](ltrace与动态库.md) | `ltrace -e`、`ltrace -S`、`ldd`、`LD_DEBUG=libs/statistics` | 靶场实测 |
| R-LDIAG-03 | [lsof与端口.md](lsof与端口.md) | `lsof -i/-p/-c`、`ss -tulpn`、`fuser`、端口到进程归属排查 | 靶场实测 |
| R-LDIAG-04 | [进程与资源.md](进程与资源.md) | `ps`/`pstree`/`top -H`、`/proc/<pid>` 的 status/cmdline/fd/maps/io | 靶场实测 |
| R-LDIAG-05 | [systemd诊断.md](systemd诊断.md) | `systemctl status/cat/show`、`list-units --failed`、`systemd-analyze blame`、unit 覆盖 | 靶场实测 |
| R-LDIAG-06 | [日志与内核消息.md](日志与内核消息.md) | `journalctl -u/--since/-k/-p err`、`dmesg -T`、`/var/log` 与轮转 | 靶场实测 |
| R-LDIAG-07 | [auditd.md](auditd.md) | `auditctl -w`、`ausearch -k`、`aureport` 与 WSL 内核支持限制 | 靶场实测（WSL 内核不支持写规则） |
| R-LDIAG-08 | [定时任务.md](定时任务.md) | `crontab -l`、`/etc/cron.d`、`systemctl list-timers`、`atq` | 靶场实测 |
| R-LDIAG-09 | [文本与JSON流水线.md](文本与JSON流水线.md) | `grep`/`awk`/`sed`/`sort`/`uniq`/`cut`/`tr`/`jq` 组合与日志聚合 | 靶场实测 |
| R-LDIAG-10 | [磁盘与挂载.md](磁盘与挂载.md) | `df -h/-i`、`du`、`findmnt`、`lsblk`、`stat`、只读 bind 挂载 | 靶场实测 |
| R-LDIAG-11 | [账户与ACL.md](账户与ACL.md) | `getent`、`id`/`umask`、`getfacl`/`setfacl`、`getcap`/`setcap`、`visudo -c` | 靶场实测 |
| R-LDIAG-12 | [内核参数.md](内核参数.md) | `sysctl -a`/`-w`、`/proc/sys`、`/etc/sysctl.d`、sysfs 属性 | 靶场实测 |
| R-LDIAG-13 | [性能跟踪.md](性能跟踪.md) | `pidstat`/`iostat`、`/proc/pressure`、perf/bpftrace 权限与 `perf_event_paranoid` | 靶场实测（perf/bpftrace 仅权限与安装状态） |
| R-LDIAG-14 | [命名空间与容器.md](命名空间与容器.md) | `lsns`、`unshare`、`nsenter`、`ip netns`、`ctr`/`crictl`/`docker` 对应检查 | 靶场实测 |
| R-LDIAG-15 | [包与文件校验.md](包与文件校验.md) | `dpkg -S/-V`、`debsums`、`rpm -V`、包管理器日志与篡改对比 | 靶场实测（rpm 文档核对） |

## 失败输出与判读

- `strace: attach: ptrace(PTRACE_SEIZE, ...): Operation not permitted` → `ptrace_scope=1`，非 root 受限制；用 root 或对自身子进程启动。
- `strace: invalid system call 'nosuchcall'` → `-e trace=` 中的调用名拼写错误。
- `unshare failed: Operation not permitted` / `nsenter: reassociate to namespaces failed` → 非 root 且缺少对应命名空间能力。
- `must be superuser to use mount` / `unable to set CAP_SETFCAP` → 需要 root/CAP_SYS_ADMIN/CAP_SETFCAP。
- `dpkg-query: no path found matching pattern /bin/ls` → usrmerge，路径改为 `/usr/bin/ls`。
- `jq: parse error: Invalid numeric literal` → 输入不是合法 JSON，先检查首行格式。

## 相关链接

- 机制与被观测对象：[进程状态](../进程状态/README.md)、[进程能力](../进程能力/README.md)、[命名空间](../命名空间/README.md)、[文件权限](../文件权限/README.md)、[权限边界](../权限边界/README.md)、[资源与cgroup](../资源与cgroup/README.md)、[审计日志](../审计日志/README.md)、[bpftrace观测](../bpftrace观测/README.md)、[systemd服务](../systemd服务/README.md)、[主机加固](../主机加固/README.md)、[安全基线](../安全基线/README.md)。
- 检测侧：[检测响应](../../检测响应/README.md)。
- 红队任务来源：[RED-HANDOFF.md](../../../RED-HANDOFF.md)。

## 来源与许可

- 命令来自本机 Kali GNU/Linux Rolling 2026.3 上各工具的实测（strace 7.3、ltrace 0.7.91、procps-ng、sysstat、util-linux、acl 2.3.2、libcap、dpkg 1.23.11、auditd 4.2.1、jq 1.8.2、rpm 6.1.0）与各自 man 页；工具许可按上游（GPL / LGPL / MIT 等）。
- 靶场脚本与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）；交付说明见 `work/redteam/lab-20261225/handoff.md`。

<!-- kb-navigation:start -->

- [auditd.md](auditd.md)
- [lsof与端口.md](lsof与端口.md)
- [ltrace与动态库.md](ltrace与动态库.md)
- [strace.md](strace.md)
- [systemd诊断.md](systemd诊断.md)
- [内核参数.md](内核参数.md)
- [包与文件校验.md](包与文件校验.md)
- [命名空间与容器.md](命名空间与容器.md)
- [定时任务.md](定时任务.md)
- [性能跟踪.md](性能跟踪.md)
- [文本与JSON流水线.md](文本与JSON流水线.md)
- [日志与内核消息.md](日志与内核消息.md)
- [磁盘与挂载.md](磁盘与挂载.md)
- [账户与ACL.md](账户与ACL.md)
- [进程与资源.md](进程与资源.md)

<!-- kb-navigation:end -->
