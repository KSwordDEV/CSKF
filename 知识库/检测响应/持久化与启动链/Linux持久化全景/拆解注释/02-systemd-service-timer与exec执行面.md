# 02 systemd 服务、定时器与执行面（service / timer / exec / socket / path）

对象（均在上游原文 `systemd/man/` 下，固定提交 `d478e6a6fdb87a18ae4c4a0587a31e5d863e2417`）：

- [`systemd.service.xml`](../上游原文/systemd/man/systemd.service.xml) 149–174、346–351、404–460、917–952、1818–1819
- [`systemd.timer.xml`](../上游原文/systemd/man/systemd.timer.xml) 105–114、190–240、265–276、371–398
- [`systemd.exec.xml`](../上游原文/systemd/man/systemd.exec.xml) 722–751、957–966、1533–1545、3408–3465、3954–3961
- [`systemd.socket.xml`](../上游原文/systemd/man/systemd.socket.xml) 183–184、266、401、417、902
- [`systemd.path.xml`](../上游原文/systemd/man/systemd.path.xml) 115–119、171、183

静态阅读，未执行 `systemctl`/未在 Linux 上搭建单元试跑。

## 1. `Type=`：服务“启动完成”的口径（systemd.service.xml 149–174 行）

原文对默认类型的定义（158–164 行）：

> If set to `simple` (the default if `ExecStart=` is specified but neither `Type=` nor `BusName=` are, and credentials are not used), the service manager will consider the unit started immediately after the main service process has been forked off (i.e. immediately after `fork()`, and before various process attributes have been configured and in particular before the new process has called `execve()` to invoke the actual service binary).

以及 171–174 行：

> Note that this means `systemctl start` command lines for `simple` services will report success even if the service's binary cannot be invoked successfully (for example because the selected `User=` does not exist, or the service binary is missing).

注释：

- 可选值共 8 个（153–155 行）：`simple`、`exec`、`forking`、`oneshot`、`dbus`、`notify`、`notify-reload`、`idle`。`simple` 的判定点是 `fork()` 后、`execve()` 前；手册直接建议 `Type=exec` 是更好的选择（163–164 行）。
- 误报/漏报含义：**`systemctl start` 返回 0 不是“程序跑起来了”的证据**。审计单元是否真能执行，要看 `Type=exec` 或 journal 里是否出现“Starting/Started”之后的失败消息。
- `Type=forking`/`notify` 类服务的启动成功更晚（父进程退出或 `sd_notify` 发送），它们失败时 `systemctl start` 才会超时/失败（规范常识）。

## 2. `ExecStart=`、`RemainAfterExit=`、`Restart=`（service.xml 346–351、404–460、917–952）

- **404–414 行**：`ExecStart=` 在非 `oneshot` 下必须恰好一条命令；`oneshot` 可多条；无 `ExecStart=` 时必须同时有 `RemainAfterExit=yes` 与至少一条 `ExecStop=`（411–413 行），既无 `ExecStart=` 也无 `ExecStop=` 的 service 无效。
- **416–418 行**：多条命令按出现顺序串行执行，某条失败且未加 `-` 前缀则后续不执行、unit 判 failed。
- **346–351 行**：`RemainAfterExit=` 默认 `no`；为 `yes` 时服务进程全部退出后单元仍为 active。这解释了为何 journal 显示 `Active: active (exited)` 的单元可能根本没有常驻进程。
- **917–952 行**：`Restart=` 可选值 `no`（默认）/`on-success`/`on-failure`/`on-abnormal`/`on-watchdog`/`on-abort`/`always`；`Type=oneshot` 的干净退出从不重启，因此 `always`/`on-success` 对 oneshot 被拒绝（950–952 行）。由 systemd 自身操作引起的停止/重启不会触发重启（922–923 行）。
- **1818–1819 行**：对 oneshot 拒绝 `always` 与 `on-success` 的校验条款（与 950–952 呼应）。

检测要点：`Restart=always` 造成同一 unit 反复 `Started`/`Main process exited`；短命进程配合 `Restart=always` 能在 `ps` 快照式采集中“消失又出现”。反过来，`RemainAfterExit=yes` 的“active 但无进程”是正常形态，不应按隐藏进程告警（预期推理）。

## 3. `ExecStartPre/Post`、`ExecReload`、`ExecStop`（service.xml 426–460、499、545）

- `ExecStartPre=`/`ExecStartPost=` 的语义与 `ExecStart=` 相同（426–440 附近），失败时后续命令不执行。
- `ExecReload=`（499 行）在 `systemctl reload` 时执行，`ExecStop=`（545 行）在停止时执行。
- **检测含义**：这些指令都是任意命令，不需要是 service 的“主程序”——往一个合法服务的 `ExecStartPre=` 里加一行，不需要任何新 unit 文件就能实现开机执行。清点 unit 时应看所有 `Exec*=` 指令的路径，而不只是 `ExecStart=`（预期推理）。

## 4. `User=`/`Group=` 的身份约束（exec.xml 722–751 行）

原文要点：

- 系统服务（由 PID 1 管理的系统管理器）与 **root 的 `systemd --user` 服务**默认用户是 `root`，可用 `User=` 改（726–729 行）。
- **“对其他任何用户的用户服务，不允许切换用户身份，故唯一合法设置是该用户服务管理器正运行的那个用户”**（729–730 行）。
- 未设组用该用户的默认组；**该设置不影响命令行带 `+` 前缀的命令**（731–732 行）——即以 `+` 为前缀的 `ExecStart=` 行会以服务管理器的权限执行（规范常识补充：`+` 绕过 `User=` 但不绕过其它沙箱）。

注释：检测上，普通用户的 `~/.config/systemd/user` 单元中写 `User=root` 是无效/不适用的，不能据此判断提权；而系统单元里 `User=root`（或省略 `User=`）才是 root 执行。

## 5. `EnvironmentFile=` 与 `Environment=`（exec.xml 3408–3465 行）

逐行解读：

- 3408–3413：读取文本文件，文件为换行分隔的变量赋值；空行、无 `=` 的行、以 `;` 或 `#` 开头的行被忽略，可作注释；文件必须 UTF-8。
- 3447–3452：参数必须是绝对路径或通配符；**文件不存在、不可读或内容非法则服务启动失败**；加 `-` 前缀则相关错误全部静默忽略；可多次指定，空字符串重置列表。
- 3454–3456：路径中不展开 `$HOME` 这类 shell 变量，用 `%` 说明符（如 `%h` 展开为用户家目录）。
- 3458–3465：文件在进程执行前“不久”读取，读取时点在服务管理器所在文件系统上、任何 bind mount 类改动之前；文件设置覆盖 `Environment=`；同名变量以后读到的为准。

检测含义（预期推理）：

- 如果一个 root 服务的 `EnvironmentFile=` 指向普通用户可写的路径（`/tmp`、用户家目录、`/etc` 下权限异常的文件），该用户就能在不改 unit 的前提下改服务的环境变量（例如 `LD_PRELOAD`——是否生效还受 systemd 对服务的环境管理约束，需实测）。
- `EnvironmentFile=` 缺失会让服务**不启动**，因此“服务突然起不来”的排错应检查它引用的文件是否存在/可读。

## 6. 其它执行面属性（exec.xml 957–966、1533–1545、3954–3961）

- `NoNewPrivileges=`（957–966）：为真时服务及其子进程不能通过 `execve()` 获得新权限（setuid/setgid/文件 capability），默认 `false`。
- `ProtectSystem=`（1533–1545）：`true` → `/usr` 与 `/boot`、`/efi` 只读；`full` → 再加 `/etc`；`strict` → 除 `/dev`、`/proc`、`/sys` 外整个层级只读。`strict` 下的服务写入 `/etc` 应失败；若观测到它成功写入 `/etc`，说明要么单元被改，要么写入来自脱离该 unit 的进程（预期推理）。
- `SyslogIdentifier=`（3954–3961）：设置日志前缀（syslog tag），默认是实际执行进程名；只在 `StandardOutput=`/`StandardError=` 为 `journal`/`kmsg`（可加 `+console`）时有效，且只作用于 stdout/stderr。日志检索不能假定 identifier 等于 unit 名。

## 7. 定时器（timer.xml 105–114、190–240、265–276、371–398）

- **109–113 行**：单调计时器 `OnActiveSec=`、`OnBootSec=`、`OnStartupSec=`、`OnUnitActiveSec=`、`OnUnitInactiveSec=`。
- **190–223 行 `OnCalendar=`**：墙钟日历表达式；**不保证精确**（197–198）；可多次指定，任一到期即触发（200–202）；日历与单调计时器可在同一 timer 单元混用（201–202）；未配准 RTC 的系统建议启用 `systemd-time-wait-sync.service`（208–214）；**休眠期间墙钟不停，恢复后会补处理休眠期间到期的事件，但连续到期多次只产生一次服务激活**（216–220）。
- **229–240 行 `AccuracySec=`**：默认 `1min`；计时器在 `OnCalendar=` 指定时刻到该时刻后 `AccuracySec=` 之间的窗口内触发。
- **265–276 行 `RandomizedDelaySec=`**：默认 0；每轮随机选 0 到该值的延迟，除非设 `FixedRandomDelay=`（269 行）；用于把相似计时器的触发摊开（273–275）。
- **371–380 行 `Unit=`**：计时器到期时激活的单元名，后缀不是 `.timer`；默认激活同名的 service。
- **384–398 行 `Persistent=`**：布尔，默认 `false`；为真时把服务上次触发时间存盘；在计时器被激活时，若计时器停用期间本该触发过至少一次，则立即触发（仍受 `RandomizedDelaySec=` 延迟）；**只对 `OnCalendar=` 有效**；`systemctl clean --what=state` 清除时间戳文件。

检测含义：`OnCalendar=*:0/5`、`Daily` 这类配置在正常软件里极普遍，单看 timer 文件不足以定性；应关联 `Unit=` 所指向的 service 的 `ExecStart=` 与执行身份。`Persistent=` 的“开机瞬间补跑”在日志里表现为 timer 刚启动服务就被触发，不是异常。

## 8. 套接字与路径激活（socket.xml 183–184、266、401、417、902；path.xml 115–119、171、183）

- `ListenStream=`/`ListenDatagram=`（socket.xml 183–184）、`ListenFIFO=`（266）、`SocketMode=`（401）、`Accept=`（417）、`Service=`（902）。套接字激活时，**服务在第一个连接到达前不存在进程**（规范常识）；`Accept=yes` 会为每个连接派生模板实例（规范常识）。清点进程快照会漏掉这类“按需启动”的持久化。
- `PathExists=`、`PathExistsGlob=`、`PathChanged=`、`PathModified=`、`DirectoryNotEmpty=`（path.xml 115–119）；`Unit=`（171）；`MakeDirectory=`（183）。
- 检测含义：path 单元让“某文件变化”触发服务，可以在目标文件被写入的瞬间看到一个 systemd 拉起的子进程——既是可利用的观测点，也意味着“文件刚被写就出现子进程”未必是文件写入者自己执行了什么（预期推理）。
