# TTY 与执行确认（R-WEB-60）

- 服务：交互式命令行会话 ｜ 端口：`<PORT>` ｜ 动作：确认会话是否为 PTY、分配交互终端、调整行列并核对命令执行身份 ｜ 工具：`script`、`stty`、`python3 pty`、`socat`、`nc`、`id`、`whoami`、`hostname`、`pwd` ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），util-linux script、socat 1.8、nc 1.10、python3 3.14 ｜ 前提：仅在授权隔离环境操作；`socat` 监听端口只绑定回环或测试网段；目标提供普通 shell 或测试会话 ｜ 占位符：`<PORT>`、`<TARGET_IP>`、`<ROWS>`、`<COLS>` ｜ 证据状态：靶场实测

## 检查与分配 PTY

`script -qec 'tty; stty -a | head -2' /dev/null`
条件：需要确认当前命令会话是否拥有终端设备以及终端行列设置时使用。
作用：`script` 在伪终端中执行命令；本地靶场输出设备名 `/dev/pts/*` 与 `speed 38400 baud; rows 0; columns 0` 等 `stty` 参数，可据此判断会话是否获得 PTY。
`python3 -c 'import pty; pty.spawn("/bin/bash")'`
条件：已进入一个无完整 PTY 或交互体验受限的本地/测试会话，需要启动带作业控制的 bash 时使用。
作用：Python 的 `pty.spawn` 分配伪终端并把标准流转交给 bash；本地使用 PTY 测试驱动验证可执行 `echo PTY_SPAWN_OK; id -u` 并返回结果与 uid。

## 调整终端参数

`stty rows <ROWS> cols <COLS>; stty size; echo "$TERM"`
条件：已获得 PTY，但终端行列错误或程序输出换行混乱时使用。
作用：设置终端行列并回读 `stty size` 与环境变量 `TERM`；本地靶场设置为 `40 120` 后输出 `40 120` 与 `xterm-256color`。
`script -qec 'stty rows 40 cols 120; stty size; echo $TERM' /dev/null`
条件：需要验证 `script` 包裹的会话中终端参数设置、尺寸回读与环境变量是否生效时使用。
作用：通过 `script` 分配 PTY 后设置行列并查询；本地靶场输出 `40 120` 与 `xterm-256color`，若仍为 `0 0` 或无 TERM，说明当前会话没有获得有效 PTY 或环境变量被覆盖。

## socat PTY 监听与测试客户端

`socat TCP-LISTEN:<PORT>,reuseaddr,fork EXEC:'/bin/bash -li',pty,stderr,setsid,sigint,sane`
条件：需要为每个接入连接提供带 PTY、stderr 与 sane 终端语义的交互 bash 时使用，仅在隔离靶场执行。
作用：socat 监听端口并为每个连接启动登录交互 bash；本地靶场中 `nc` 客户端发送 `echo SOCAT_PTY_OK; stty -a | head -1; exit` 后收到执行结果与 baud 行，同时输出中会混有提示符转义序列。
`printf 'echo SOCAT_PTY_OK; stty -a | head -1; exit\n' | nc '<TARGET_IP>' '<PORT>'`
条件：已在测试端启动 socat PTY 监听并需要验证交互命令与终端模式时使用。
作用：客户端连接后立即发送带执行确认的命令并退出；预期输出包含 `SOCAT_PTY_OK` 与 `speed 38400 baud; rows ...` 行，原始输出中的 ANSI/OSC 序列应先清理再记录。

## 执行确认与替代工具

`id; whoami; hostname; pwd`
条件：进入获授权的测试会话后，需要确认当前身份、主机名、工作目录与命令执行上下文时使用。
作用：一次输出 uid/gid、当前用户名、主机名和当前目录；记录证据时应将用户名、主机名与路径替换为通用占位符或脱敏，不要写入公开卡片与报告。
`rlwrap nc -lvnp '<PORT>'`
条件：监听端需要命令历史和行编辑时使用；本地未安装 `rlwrap`，此命令为文档核对分支。
作用：为 nc 监听会话提供 readline 行编辑与历史；没有 rlwrap 时使用普通 `nc`/`ncat` 监听，或直接使用 PTY 升级方式。
`ttyd -p '<PORT>' /bin/bash`
条件：需要在浏览器中提供交互终端或在隔离靶场展示会话时使用；本地未安装 `ttyd`，此命令为文档核对分支。
作用：`ttyd` 通过 HTTP/WebSocket 暴露终端；必须绑定受控接口并设置认证，避免暴露真实 shell。

## 预期输出与失败分支

- `script` 检查成功时输出 `/dev/pts/*` 与 `speed 38400 baud` 等行；`stty rows <ROWS> cols <COLS>` 后 `stty size` 应返回设置的行列值，`TERM` 取决于当前环境。
- 在非 PTY 管道中运行 `pty.spawn` 可能直接失败或无输出；通过 `script -qec` 或已分配的 PTY 运行可稳定进入交互 shell。
- `socat` 监听端口被占用、没有权限绑定端口或 `fork/pty` 选项不可用时启动失败；客户端连接后若无输出，检查监听端标准输入/输出是否被重定向及目标 shell 是否启动。
- `rlwrap`、`ttyd` 缺失时命令直接报 not found；普通 `nc` 不具备完整行编辑，PowerShell/Linux 提示符中的控制序列可能被误当成数据。
- 交互会话可能泄露用户名、主机名、工作目录、tmux/screen 环境变量与终端历史；保存日志前应清理或脱敏。

## 对应检测观测

- 进程审计可观察到 `script`、`python3` 的 `pty.spawn`、`socat` 的 `fork/pty` 参数以及 `bash -li` 子进程；父进程与监听端异常连接是典型特征。
- 目标访问/认证日志与网络流量中出现异常的交互端口监听、进出连接与持续会话；PTY 会话通常伴随终端控制序列和交互延迟。
- `stty`、`tty`、`hostname`、`whoami` 等连续环境确认命令可在 shell 历史、auditd 或 EDR 行为链中留下记录。

## 来源与许可

- 项目自行补写，MIT 许可；`script`、`stty`、`pty.spawn`、`socat` PTY 监听与 `nc` 客户端在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场实测，`rlwrap`/`ttyd` 分支已标注文档核对。
- util-linux `script`、socat、nc、Python、bash 的许可以各自项目为准；socat 为 GPL-2.0，util-linux 为 GPL-2.0，bash 为 GPL-3.0（以发行版项目说明为准）。
