# launchd 主进程、域初始化与运行时注释

对象：归档 [`上游原文/launchd/src/launchd.c`](../上游原文/launchd/src/launchd.c)、[`src/runtime.c`](../上游原文/launchd/src/runtime.c)、[`src/ipc.c`](../上游原文/launchd/src/ipc.c)，固定提交 `d448a1c8f70a61202f8705f94337f686b87c30c4`。行号均指该提交的本地归档文件。静态源码注释，未编译未运行。许可为 Apache-2.0，见 [LICENSE-APACHE-2.0.txt](../上游原文/launchd/LICENSE-APACHE-2.0.txt)。

## 1. 入口 `main`（launchd.c:118–278 行）

| 行号 | 代码/动作 | 机制解释 |
|---|---|---|
| 131–133 | 对 STDIN/STDOUT/STDERR 调 `testfd_or_openfd(..., _PATH_DEVNULL, ...)` | 若标准描述符未打开，用 `/dev/null` 补上；不能理解成 launchd 永远没有控制台输出，PID 1 分支之后会单独 `open(_PATH_CONSOLE)` 并 `fdopen`（177–183 行）。 |
| 135–151 | `.launchd_use_gmalloc` / MallocStackLogging 分支 `execv(argv[0], argv)` 或清理环境 | 调试开关可在极早期自 exec，检测时进程短暂再次出现同一可执行体是设计内行为。对应布尔值在 `do_file_init`（runtime.c:1395–1417 行）按配置文件是否存在设置。 |
| 153–161 | `getopt` 只认 `-s`；未知参数写 stderr 后继续 | 单用户模式标记传给 `jobmgr_init(sflag)`（274 行）。 |
| 163–166 | `getpid() != 1 && getppid() != 1` 时退出 | 允许 PID 1 本体，也允许由 PID 1 拉起的一次性用户实例（此时父进程是 1）。不是任意 launchctl 客户端直接运行的。 |
| 168 | `launchd_runtime_init()` | 建 kqueue、Mach port set、内部服务端口并启动需求线程，详见第 2 节。 |
| 170–172 | `PATH` 不存在时设 `_PATH_STDPATH` | 这是 launchd 自己及子进程默认 PATH 的来源；检测必须记录 plist 可覆盖的进程环境，不能只依赖固定继承链。 |
| 174–229 | PID 1 路径：`pid1_magic_init`、打开 console、启动 `update_thread` | `launchd_flat_mach_namespace=false`（228 行）说明 PID 1 的命名空间上下文与用户实例不同；本分支还安装 `handle_pid1_crashes_separately`。 |
| 230–271 | 每用户路径：构造 `com.apple.launchd.peruser.%u`、数据库/日志目录、读取 audit session 并 `ipc_server_init` | 域标签、UID 与审计会话是后续归属判断的关键；`getaudit_addr` 失败不致命，仅不影响继续运行。日志中的“Our audit session ID is …”有助于区分用户实例。 |
| 273–277 | `monitor_networking_state()`、`jobmgr_init(sflag)`、`launchd_runtime_init2()`、`launchd_runtime()` | 先有域和信号初始化再进入事件循环；`launchd_runtime` 在 runtime.c:593–597 行。 |

### 1.1 `handle_pid1_crashes_separately`（launchd.c:280–295 行）

把 SIGILL、SIGFPE、SIGBUS、SIGTRAP、SIGABRT、SIGSEGV 交给 `fatal_signal_handler`（`SA_SIGINFO`）。这与 `launchd_runtime_init2` 中忽略的一组信号不同，后者是用户实例和普通子环境的信号处理框架。崩溃诊断路径会涉及 `/var/log/launchd-pid1.crash` 及复制 PID 1 进程（332 行起、311 行常量）；它属于 launchd 自保护/诊断，不是恶意持久化机制。

### 1.2 `update_thread`（launchd.c:297–309 行）

`launchd_sync_frequency = 30`（116 行）定义默认循环；线程将自身 I/O 策略设为 `IOPOL_THROTTLE` 后按周期调用 `sync()`。PID 1 启动时会创建并 detach 这个线程（223–225 行），因此常驻进程列表里看到额外线程或周期性 sync 不是异常服务。

## 2. `launchd_runtime_init`（runtime.c:183–206 行）

- 187 行：`kqueue()` 建主事件队列。
- 189–191 行：`mach_port_allocate` 建 `demand_port_set` 与 `ipc_port_set` 两个 port set，并把 `demand_port_set` 以 `EVFILT_MACHPORT` 注册到 kqueue 的 `kqmportset_callback`。
- 193–194 行：创建内部接收端口 `launchd_internal_port` 并为自己取得发送权；随后 201 行用 `runtime_add_mport` 绑定 `launchd_internal_demux`。
- 196–199 行：计算消息缓冲大小，取 vproc 与 xpc 域两种消息联合体的较大者。此处决定后续 XPC 请求接收上限。
- 202–203 行：创建并 detach `kqueue_demand_thread`，其入口 `kqueue_demand_loop` 在 518 行。
- 205 行：sysctl `vfs.generic.noremotehang`；与 `runtime_fork` 子进程中的设置相呼应，避免访问远端挂载时挂起。

### 2.1 `kqueue_demand_loop` 与 Mach port 事件（runtime.c:478–592 行）

源码 518–543 行是需求线程循环。它等待 `demand_port_set` 上的事件，再转到 `x_handle_kqueue` 处理。与启动链相关的重点是：**launchd 并非只靠 plist 文件变更触发启动**，运行中的需求来自进程退出、Mach 端口需求/bug 事件和定时器等。检测日志中应区分“因文件/启动项而启动”和“因按需请求而启动”。

### 2.2 `launchd_runtime_init2`（runtime.c:209–218 行）

遍历 `sigigns`，用 `sigaddset` 加入 `sigign_set` 并 `signal(..., SIG_IGN)`。`runtime_fork` 会在 fork 前后按这个集合屏蔽/恢复信号。这解释了 launchd 子进程继承的部分信号处置和 fork 时的短暂屏蔽。

## 3. `runtime_fork`（runtime.c:637–674 行）：父子的关键差异

```c
r = fork();
saved_errno = errno;
if (r != 0) {
    ... /* 恢复 SIG_IGN 与旧信号掩码 */ ...
    launchd_set_bport(MACH_PORT_NULL);
} else {
    pid_t p = -getpid();
    sysctlbyname(/* vfs.generic.noremotehang */, NULL, NULL, &p, sizeof(p));
    sigprocmask(SIG_SETMASK, &emptyset, NULL);
}
```

注释：

- 646–648 行在 fork 前先把本次任务的 bootstrap port 设成 `bsport`，让子进程能访问所属 launchd 域。
- 父进程 664 行清空自己的 bootstrap port，防止父 launchd 使用子进程的域端口；这是域隔离的实现要点。
- 子进程恢复空信号掩码并调用 `noremotehang`；之后在 `job_start_child` 中改换执行体。
- **检测意义**：只通过 PPID 判断从属关系可能不够。子进程的 bootstrap 域由调用时传入的 `bsport` 决定，配合 `com.apple.launchd.peruser.<uid>` 等域标签判断所属实例更可靠。`bsport` 的生成和选择在 `job_start` 一侧（`runtime.c` 之外），本段不展开。

## 4. 事件循环 `launchd_runtime2`（runtime.c:1022–1068 行）

- 每轮先 `launchd_log_push()` 刷新日志缓冲（1024–1025 行）。
- 1029 行：`xpc_pipe_try_receive(ipc_port_set, &request, &recvp, launchd_mig_demux, msg_size, 0)`。它既可收到 XPC 请求对象 `request`，也可收到 MIG 请求（result=0 且 request=NULL）。
- 1030–1040 行：有 XPC 对象时先交 `xpc_event_demux`，否则交 `xpc_process_demux`。任一处理返回真即 `handled=true`。
- 1042–1046 行：未处理则打 `XPC routine could not be handled.` 并继续。
- 1049–1059 行：有回复则 `xpc_pipe_routine_reply`，`EPIPE` 不报错，其他失败记 `Failed to send reply message: 0x%x`。
- 1064–1066 行：MIG/XPC 接收返回 `EINVAL` 时记 `Rejected invalid request message.`；其他 result=0 记 `MIG request.`。

这说明 launchd 的事件接收、legacy MIG 与 XPC 服务是汇聚在同一事件循环上的。日志中出现 XPC 请求未必与某次持久化建立相关，需要结合 PID/域/接口。

### 4.1 `do_file_init`（runtime.c:1376–1490+ 行）

仅列与本专题有关的行：

- 1380–1383 行：计算 mach 时间换算，供超时/间隔日志使用；1385 行记录系统启动墙钟。
- 1387–1389 行：`getpid() == 1` 才设 `pid1_magic=true`；这是 PID 1 与用户实例分支的原始标记。
- 1391–1393 行：存在 `/AppleInternal` 且不存在 `/var/db/disableAppleInternal` 时开启 `launchd_apple_internal`，影响可用配置（开发/内部机行为不能直接外推到普通机）。
- 1395–1417 行：通过 `config_check` 探测 `.launchd_use_gmalloc`、`.launchd_log_shutdown`、`.launchd_log_debug`、`.launchd_log_perf`、`/etc/rc.cdrom`、`.launchd_allow_global_dyld_envvars` 等开关；这些是环境文件而非 plist。非 PID1 默认不开启允许全局 DYLD 环境的标志，但若对应文件存在会改标志并在 252–254 行输出警告。
- 1421–1431 行：PID 1 才从 `kern.bootargs` 检测 `-v`、`launchd_trap_sigkill_bugs`、`launchd_no_jetsam_perm_check` 等调试/行为开关。安全规则不应假定这些 boot-arg 在所有机器都存在。

## 5. `ipc_server_init`（ipc.c:91–170 行）与命令入口（329–457 行）

### 5.1 套接字区分 PID 1 与每用户实例

- 105–125 行：`pid1_magic` 为真时使用 `LAUNCHD_SOCK_PREFIX` 目录，`sun_path` 为该前缀下的 `/sock`；保证目录存在，`mkdir` 权限 `S_IRWXU`。
- 126–133 行：其他实例用 `_PATH_TMP launchd-%u.XXXXXX` 模板 + `mkdtemp` 建临时目录，套接字在 `$TMPDIR/launchd-<pid>.XXXXXX/sock`。
- 146–157 行：设置 `umask(S_IRWXG|S_IRWXO)` 后 bind、listen；这使套接字对同机其他用户不易直接访问，但规则判断不要只看文件名。
- 162–165 行：把监听 fd 用 `EVFILT_READ` 注册到 kqueue，回调 `kqipc_listen_callback`。
- 167–170 行：记录 `ipc_inited`、`sockdir`、`sockpath`。

### 5.2 `ipc_readmsg`（330–357 行）与 `ipc_readmsg2`（360–457 行）

- `ipc_readmsg` 只接受字典或字符串消息，其他类型回 `EINVAL`；字典逐项调 `ipc_readmsg2`，字符串单命令调用；没有回复则回 `ENOSYS`（342–344 行）。接收后 `ipc_close_fds` 清掉 fd 传递。
- `ipc_readmsg2` 权限判断（370–378 行）：桌面构建（`!TARGET_OS_EMBEDDED`）`allow_privileged_ops = !rmc->c->j`。注释明确说“Do not allow commands other than check-in to come over the trusted socket on the Desktop”。也就是说，已与某个 job 关联的连接只能 `CHECKIN`（380–382 行），其他管理命令只在无 job 的客户端（如 launchctl 的本机控制端）接受。
- 383 行起的命令分派：STARTJOB 走 `job_dispatch(j,true)`；STOPJOB 走 `job_stop`；REMOVEJOB 走 `job_remove`；SUBMITJOB 对数组用 `job_import_bulk`，否则 `job_import`（406–431 行）。GETJOB 使用 `job_find(NULL, label)` 返回 `job_export`（440–446 行）。
- 与持久化相关的关键事实：**提交 plist 是通过已认证/受权限保护的 IPC 完成，而不是“写文件即被 launchd 采纳”**。macOS 的 LaunchAgents/LaunchDaemons 通常由系统在登录/启动过程中导入或由 launchctl bootstrap 显式提交；本段只说明机内旧式 launchd 接收提交的路径，现代 launchctl/SMAppService 的权限层在此快照之外。

## 6. 主流程总结与观测点

```text
main
  ├─ 极早期 fd/调试开关 → PID1 或 peruser 域初始化
  ├─ launchd_runtime_init : kqueue + Mach port set + demand thread
  ├─ jobmgr_init(sflag)  : root_jobmgr（system 或 background 会话）+ xpc system domain
  └─ launchd_runtime_init2 → launchd_runtime2(max_msg_size)
       ├─ xpc_pipe_try_receive(ipc_port_set)
       ├─ xpc_event_demux / xpc_process_demux
       └─ 回复 XPC；MIG 请求另行 demultiplex
```

可核对的观测落点：

1. 同一 host 的 launchd 实例：PID 1 与 `com.apple.launchd.peruser.<uid>` 标签；用户实例通常父进程为 PID 1。
2. `launchd_runtime2` 的日志字符串：`XPC request.`、`XPC routine could not be handled.`、`Rejected invalid request message.`。这些属于 launchd 通信，不直接表示某 plist 被成功加载。
3. `runtime_fork` 的 `bsport` 与父进程清空 `MACH_PORT_NULL` 决定子进程通讯域；仅看 PPID=launchd 不能判定作业属于系统域还是某用户域。
4. 崩溃诊断模式会多出 fork 与 `task_set_bootstrap_port(MACH_PORT_NULL)`，并非攻击。

## 7. 出处与许可

- 来源：Apple `launchd`，<https://github.com/apple-oss-distributions/launchd>，提交 `d448a1c8f70a61202f8705f94337f686b87c30c4`，取得 2026-12-20；文件头 Apache-2.0，全文 [LICENSE-APACHE-2.0.txt](../上游原文/launchd/LICENSE-APACHE-2.0.txt)。
- 本注释为中文补写，短引用保留原代码；未修改原文；仅静态阅读，未编译运行。
