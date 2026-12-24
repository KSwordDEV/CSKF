# seccomp 过滤规则观察命令卡（R-CTF-05）

- 服务：本地 ELF 沙箱与 seccomp-BPF 观察 ｜ 端口：不适用 ｜ 动作：检查保护、反汇编 seccomp 过滤器并观察被拒绝的系统调用 ｜ 工具：`checksec`、`seccomp-tools`、`strace` ｜ 适用系统与版本：Linux x86-64；checksec 2.6.0、seccomp-tools 1.7.1、strace 当前版本 ｜ 前提：样本可执行且已获得运行许可；`seccomp-tools` 通过 Ruby gem 安装；不要在没有授权的进程上调试 ｜ 占位符：`<BINARY>`、`<ARGS>`、`<TRACE_FILE>` ｜ 证据状态：靶场实测

## 检查与反汇编过滤器

`checksec --file=<BINARY>`
条件：需要先确认 ELF 的 RELRO、canary、NX、PIE 等通用保护时使用。
作用：输出保护字段；本机实测 `checksec` 能显示 `Full RELRO`、`Canary found`、`NX enabled`、`PIE enabled`，但不会把裸 BPF seccomp 过滤器显示成单独的 seccomp 字段，不能据此判断没有沙箱。
`seccomp-tools dump ./<BINARY>`
条件：程序在启动或进入主逻辑前通过 `prctl`/`seccomp` 装载 BPF 过滤器，且需要查看允许的系统调用白名单时使用。
作用：启动样本并读取过滤器反汇编；本机实测输出 `A = sys_number`、`if (A != read) goto ...`、`return ALLOW`、`return KILL_PROCESS` 等 BPF 指令，能直接看到仅允许 `read`、`write`、`exit`、`exit_group`。
`seccomp-tools dump ./<BINARY>`
条件：需要确认二进制完全没有安装 seccomp 过滤器时使用；样本应能正常结束或进入可观察断点。
作用：本机对普通 ELF 实测输出 `input:`、`done` 和 `[WARN] No seccomp filter was installed.`，可作为“未启用 seccomp”的证据。

## 运行时观察与白名单解释

`strace -f ./<BINARY>`
条件：`seccomp-tools` 不可用、需要观察过滤器安装后第一个被拒绝的系统调用时使用。
作用：跟踪所有线程的系统调用；本机实测先出现 `prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, {len=10,...}) = 0`，随后 `fstat(1, ...)` 触发 `+++ killed by SIGSYS +++`，与 BPF 只允许 `read/write/exit/exit_group` 的规则一致。
`strace -f -o <TRACE_FILE> ./<BINARY> <ARGS>`
条件：需要把系统调用记录保存到文件以便与 seccomp-tools 输出逐行对照时使用。
作用：将 trace 写入 `<TRACE_FILE>`，保留 `prctl` 安装点、被拒绝的 syscall 编号和信号终止记录；本机以屏幕输出验证了同一行为，文件重定向为等价用法。

## 预期输出与失败分支

- `seccomp-tools dump` 输出的 BPF 表按 `line CODE JT JF K` 排列；`return ALLOW`（`0x7fff0000`）表示放行，`return KILL_PROCESS`（`0x80000000`）表示发送 `SIGSYS`，`return ERRNO` 表示向调用方返回错误码。不要把 `checksec` 未列出 seccomp 误判为无沙箱。
- 本机样本允许 `read`、`write`、`exit`、`exit_group`，因此 glibc 在输出前调用 `fstat(1, ...)` 被内核杀死；如果程序使用 `openat`、`mmap`、`brk`、`futex` 等，需要把这些 syscall 加入白名单或修改过滤器返回 `SECCOMP_RET_ERRNO` 再测试。
- `seccomp-tools dump` 可能因 `ptrace` 权限或容器安全策略失败，报 `Operation not permitted`；可改用 `strace -f`，或在允许 ptrace 的隔离环境运行。
- `strace` 本身会改变系统调用时序，且静态链接/被 strip 的样本可能无法解析符号；`strace` 输出中没有 `PR_SET_SECCOMP` 但程序仍被 `SIGSYS` 终止时，应检查是否由子进程或线程安装过滤器。
- 样本不是 ELF、架构不匹配或缺少执行权限时会直接报错；`seccomp-tools` 依赖 Ruby 运行时，升级后若 native 扩展缺失需重新安装 gem。

## 对应检测观测

- Linux 审计或 eBPF 可观测 `prctl(PR_SET_NO_NEW_PRIVS, 1, ...)` 与 `prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ...)`；安装过滤器后的 `SIGSYS` 终止和 `seccomp` 拒绝计数可在内核审计/运行时安全工具中看到。
- `strace` 与 `seccomp-tools` 都依赖 `ptrace`，会留下调试器附加、系统调用跟踪和子进程关系；如果在生产主机运行，应与正常服务进程基线区分。
- 针对容器的沙箱逃逸分析，可把 allowlist 中缺失的 `openat`、`mount`、`ptrace`、`bpf` 等高危 syscall 与 [容器逃逸](../../../Linux/Linux攻击面/README.md) 的检查项对照，但不要仅凭静态白名单推断实际可利用性。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 seccomp-tools 1.7.1、strace 与 checksec 2.6.0 在隔离小样本上的实测输出整理。
- seccomp-tools 为 MIT 许可，strace 为 GPL-2.0-or-later，checksec 以仓库许可证为准；BPF 指令含义应与 Linux 内核 seccomp 文档核对。
