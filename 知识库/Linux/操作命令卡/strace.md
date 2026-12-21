# strace 跟踪（R-LDIAG-01）

- 适用系统与版本：Linux；实测 strace 7.3（Kali GNU/Linux Rolling 2026.3，WSL2 内核 6.18.33.2-microsoft-standard-WSL2）。
- 前提：对目标进程有 ptrace 权限（同用户且受 Yama `ptrace_scope` 限制；root 可越过），或直接由 `strace` 启动子进程。
- 占位符：`<PID>`、`<PROG>`、`<OUTFILE>`、`<SYSCALL>`。
- 证据状态：靶场实测（`work/redteam/lab-20261225/raw/run2.txt` 第 1–65 行、`raw/run9.txt` 第 39–57 行）。

## 启动程序并只跟踪指定系统调用

```bash
# -e trace=execve,openat 只记录这两类调用，避免全量输出淹没关键行；-o 把跟踪结果写入文件，程序自身的 stdout 仍留在终端
strace -e trace=execve,openat -o st_exec.txt /bin/ls /etc/hostname
# 回看末尾带退出状态的行
tail -3 st_exec.txt
```

实测 `st_exec.txt` 开头：

```text
execve("/bin/ls", ["/bin/ls", "/etc/hostname"], 0x7fffd2784f38 /* 25 vars */) = 0
openat(AT_FDCWD, "/etc/ld.so.cache", O_RDONLY|O_CLOEXEC) = 3
openat(AT_FDCWD, "/usr/lib/x86_64-linux-gnu/libselinux.so.1", O_RDONLY|O_CLOEXEC) = 3
openat(AT_FDCWD, "/etc/hostname", O_RDONLY) = 3
```

判读：`execve` 的第二个参数是 argv 原文，检出可疑命令行最直接；`openat` 返回 `3` 表示 fd 3，`-1 ENOENT` 表示文件不存在，不是报错中断。

## 同时打时间戳并放宽字符串长度

```bash
# -tt 每行前加微秒级绝对时间（对齐日志时间线用）；-s 80 把默认 32 字节的字符串参数截断上限放宽到 80
strace -tt -s 80 -e trace=openat cat /etc/hostname 2>&1 | tail -6
```

实测输出：

```text
13:14:29.917595 openat(AT_FDCWD, "/etc/hostname", O_RDONLY) = 3
WangWeiCM-Workspace
13:14:29.933356 +++ exited with 0 +++
```

## 统计各系统调用耗时与次数

```bash
# -c 汇总模式：按调用次数/耗时排序输出表；-f 跟随 fork 出的子进程（多线程/子进程程序必须加）
strace -c -f ls /etc >/dev/null
```

实测前几行：

```text
% time     seconds  usecs/call     calls    errors syscall
 21.47    0.006322         210        30           mmap
 21.33    0.006281         179        35        14 openat
 13.27    0.003907         169        23           close
```

`errors` 列非零通常是正常的路径探测（ENOENT），不能直接当故障。

## 观察信号与网络系统调用

```bash
# -e trace=signal 只记录信号投递与处理注册，适合确认进程被谁以什么信号终止
strace -e trace=signal -f bash -c 'kill -TERM $$'
# -e trace=network 只记录 socket/bind/listen/connect/accept，适合看程序监听了哪个地址
strace -f -e trace=network -o st_net.txt python3 -c "import socket;s=socket.socket();s.bind(('127.0.0.1',18081));s.listen(1)"
grep -E 'bind|listen' st_net.txt
```

实测 `st_net.txt` 片段：

```text
socket(AF_INET, SOCK_STREAM|SOCK_CLOEXEC, IPPROTO_IP) = 3
bind(3, {sa_family=AF_INET, sin_port=htons(18081), sin_addr=inet_addr("127.0.0.1")}, 16) = 0
listen(3, 1)                      = 0
```

## 附加到运行中的进程

```bash
# -p 附加到已存在进程；可重复；-f 同时跟子进程。需要 ptrace 权限，普通用户常被 Yama 拦住
strace -p <PID> -e trace=nanosleep
# 以 root 执行同样的附加（或把 /proc/sys/kernel/yama/ptrace_scope 设为 0）
sudo strace -p <PID> -e trace=nanosleep
```

实测（非 root，`ptrace_scope=1`）：

```text
strace: attach: ptrace(PTRACE_SEIZE, 24245): Operation not permitted
strace: sysctl kernel.yama.ptrace_scope = 1 may be restricting this attach
```

实测（root）：`strace: Process 25012 attached` / `detached`。也可见内核日志 `ptrace attach of ... was attempted by ...`，写入 `journalctl -k` 与 `dmesg`。

## 观察退出过程

```bash
# 外层用 timeout 结束受跟踪程序，可看到因超时产生的 SIGTERM 与退出码 124
strace -e trace=write timeout 1 sh -c 'echo hi; sleep 3'
```

实测尾部：`--- SIGTERM {si_signo=SIGTERM, si_code=SI_USER, ...} ---` 与 `+++ exited with 124 +++`。

## 失败输出与下一分支

- `Operation not permitted`：Yama `ptrace_scope=1` 只允许 trace 自己或子进程；确认是否需要以 root 重跑，或从程序启动阶段就套 `strace`。
- `strace: invalid system call 'nosuchcall'`：`-e trace=` 里的调用名拼错，用 `strace -e trace=all -c /bin/true` 看可用集合。
- 跟踪后程序明显变慢：每条调用都要上下文切换，生产环境优先用 `-e trace=` 收窄或改用 [bpftrace观测](../bpftrace观测/README.md) 的低开销探针。
- 容器内看到的是容器 PID namespace 的编号，先核对 `/proc/<pid>/status` 的 `NSpid`（见 [进程状态](../进程状态/README.md)）。

## 对应检测观测

- 被跟踪进程会留下 `PTRACE_ATTACH/PTRACE_SEIZE` 调用；内核审计或 eBPF 探针可观察非调试器对敏感进程的 ptrace（与 [Linux进程注入与内存执行](../../检测响应/内存与执行环境/README.md) 同一观测面）。
- Yama 拒绝 attach 时内核会打印 `ptrace attach of "<comm>"[pid] was attempted by "<comm>"[pid]`，在 `journalctl -k`/`dmesg` 中可见。

## 来源与许可

- 命令来自 strace 7.3（strace 项目 GPL-2.0）实测与 `strace -h` 输出的选项清单。
- 靶场配置与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）。
