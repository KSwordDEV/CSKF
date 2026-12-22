# strace 跟踪（R-LDIAG-01）

- 服务：Linux 用户态进程与内核系统调用接口（ptrace/Yama） ｜ 端口：— ｜ 动作：跟踪指定系统调用、统计调用次数与耗时、观察信号与网络调用、附加运行中进程及退出过程 ｜ 工具：`strace` ｜ 适用系统与版本：Linux（内核 ptrace/Yama）；strace 6.x–7.x（核对版本 7.3） ｜ 前提：对目标进程有 ptrace 权限（同用户且受 Yama `ptrace_scope` 限制；root 可越过），或由 strace 直接启动子进程 ｜ 占位符：`<PID>`、`<OUTFILE>` ｜ 证据状态：靶场实测

## 启动程序并只跟踪指定系统调用

`strace -e trace=execve,openat -o <OUTFILE> /bin/ls /etc/hostname`
条件：需要从启动阶段抓指定系统调用、同时保留程序自身 stdout 时使用。
作用：-e trace=execve,openat 只记录这两类调用，避免全量输出；-o 把跟踪结果写入 `<OUTFILE>`，程序 stdout 仍留在终端。
`tail -3 <OUTFILE>`
条件：回看跟踪文件末尾的退出状态行时使用。
作用：输出最后几行，`+++ exited with 0 +++` 表示进程正常退出；`execve("/bin/ls", ["/bin/ls", "/etc/hostname"], ...) = 0` 中第二个参数是 argv 原文，检出可疑命令行最直接；`openat(AT_FDCWD, "/etc/ld.so.cache", O_RDONLY|O_CLOEXEC) = 3` 返回 `3` 表示拿到 fd 3，`-1 ENOENT` 表示文件不存在，不是跟踪中断。

## 同时打时间戳并放宽字符串长度

`strace -tt -s 80 -e trace=openat cat /etc/hostname 2>&1 | tail -6`
条件：需要把每行与日志时间线对齐，并避免长路径/参数被截断时使用。
作用：-tt 每行加微秒级绝对时间，-s 80 把字符串参数截断上限从默认 32 放宽到 80；2>&1 把 stderr 的跟踪行并入管道。输出形如 `HH:MM:SS.uuuuuu openat(AT_FDCWD, "/etc/hostname", O_RDONLY) = 3`，末尾为 `+++ exited with 0 +++`。

## 统计各系统调用耗时与次数

`strace -c -f ls /etc >/dev/null`
条件：需要汇总各系统调用的次数、耗时与错误数时使用。
作用：-c 汇总模式按次数/耗时输出 `% time seconds usecs/call calls errors syscall` 表；-f 跟随子进程（多线程/多进程程序必须加）；`>/dev/null` 丢弃程序输出。`errors` 列非零通常是正常路径探测（ENOENT），不能直接当故障。

## 观察信号与网络系统调用

`strace -e trace=signal -f bash -c 'kill -TERM $$'`
条件：需要确认进程被谁以什么信号终止时使用。
作用：-e trace=signal 只记录信号投递与处理注册，-f 跟随子进程，输出含 `--- SIGTERM {si_signo=SIGTERM, si_code=SI_TKILL, ...} ---`。
`strace -f -e trace=network -o <OUTFILE> python3 -c "import socket;s=socket.socket();s.bind(('0.0.0.0',8080));s.listen(1)"`
条件：需要看程序绑定了哪个地址端口、监听了哪个 socket 时使用；示例端口 8080 可换成待核对端口。
作用：-e trace=network 只记录 socket/bind/listen/connect/accept 等调用，-f 跟随子线程/子进程，-o 写入 `<OUTFILE>`。
`grep -E 'bind|listen' <OUTFILE>`
条件：从网络调用跟踪中筛出绑定与监听结果时使用。
作用：输出如 `bind(3, {sa_family=AF_INET, sin_port=htons(8080), sin_addr=inet_addr("0.0.0.0")}, 16) = 0` 与 `listen(3, 1) = 0`，返回 0 表示绑定与监听成功。

## 附加到运行中的进程

`strace -p <PID> -e trace=nanosleep`
条件：目标进程已运行且当前用户有 ptrace 权限时使用；普通用户受 Yama 限制。
作用：-p 附加到已有进程（可重复），-e trace=nanosleep 只看 nanosleep；非 root 且 `ptrace_scope=1` 时输出 `strace: attach: ptrace(PTRACE_SEIZE, <PID>): Operation not permitted` 与 `strace: sysctl kernel.yama.ptrace_scope = 1 may be restricting this attach`。
`sudo strace -p <PID> -e trace=nanosleep`
条件：需要以 root 越过 Yama 限制（或把 `ptrace_scope` 设为 0）时使用。
作用：以 root 附加会输出 `strace: Process <PID> attached` / `detached`；内核日志亦可见 `ptrace attach of ... was attempted by ...`（`journalctl -k` / `dmesg`）。

## 观察退出过程

`strace -e trace=write timeout 1 sh -c 'echo hi; sleep 3'`
条件：需要观察程序被信号终止时的信号与退出码时使用。
作用：外层 `timeout 1` 到期发送 SIGTERM，strace 记录 `--- SIGTERM {si_signo=SIGTERM, si_code=SI_USER, ...} ---` 与 `+++ exited with 124 +++`（124 为 timeout 的超时退出码）。

## 预期输出与失败分支

- `Operation not permitted`：Yama `ptrace_scope=1` 只允许跟踪自己或子进程；确认是否需要以 root 重跑，或从程序启动阶段就套 `strace`。
- `strace: invalid system call 'nosuchcall'`：`-e trace=` 里的调用名拼错，用 `strace -e trace=all -c /bin/true` 看可用集合。
- 跟踪后程序明显变慢：每条调用都要上下文切换，生产环境优先用 `-e trace=` 收窄或改用 [bpftrace观测](../bpftrace观测/README.md) 的低开销探针。
- 容器内看到的是容器 PID namespace 的编号，先核对 `/proc/<PID>/status` 的 `NSpid`（见 [进程状态](../进程状态/README.md)）。

## 对应检测观测

- 被跟踪进程会留下 `PTRACE_ATTACH/PTRACE_SEIZE` 调用；内核审计或 eBPF 探针可观察非调试器对敏感进程的 ptrace（与 [Linux进程注入与内存执行](../../检测响应/内存与执行环境/README.md) 同一观测面）。
- Yama 拒绝 attach 时内核会打印 `ptrace attach of "<comm>"[pid] was attempted by "<comm>"[pid]`，在 `journalctl -k` / `dmesg` 中可见。

## 来源与许可

- 命令来自 strace 7.3（strace 项目 GPL-2.0）与 `strace -h` 选项清单、隔离靶场实测。
- 项目补写部分采用 MIT 许可。
