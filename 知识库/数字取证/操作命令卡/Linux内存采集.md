# Linux 内存与进程采集（R-DFIR-03）

- 服务：Linux 主机内存与进程现场 ｜ 端口：— ｜ 动作：采集进程/网络/模块快照，并在可行时采集物理内存镜像 ｜ 工具：`ps`、`ss`、`lsmod`、`findmnt`、`lsof`、`avml`、`insmod`、`rmmod` ｜ 适用系统与版本：Linux（Kali Rolling 2026.3 实测进程与 `/proc` 快照）；AVML 与 LiME 按官方文档 ｜ 前提：`/proc` 可读即可做进程与网络快照；内存镜像需 root、可加载内核模块或 `/dev/mem`，并受 `CONFIG_STRICT_DEVMEM`／内核锁定限制 ｜ 占位符：`<OUT>`（输出目录） ｜ 证据状态：靶场实测

## 进程与网络状态快照（无需 root）

`ps -eo pid,ppid,user,stat,lstart,cmd --sort=-pid > <OUT>/ps.txt`
条件：可读 `/proc` 的普通用户即可执行，用于固定采集时刻的进程全表。
作用：`-eo` 选择 PID、PPID、用户、状态、启动时间与命令行，`--sort=-pid` 按 PID 倒序，输出写入 `<OUT>/ps.txt`。

`ss -lntup > <OUT>/ss.txt`
条件：活体主机需要保留当前监听端口与进程对应关系时执行。
作用：`-l` 只看监听，`-n` 不解析服务名，`-t`/`-u` 含 TCP/UDP，`-p` 显示进程名与 PID。

`cat /proc/net/tcp > <OUT>/proc_net_tcp.txt`
条件：需要内核原始连接表、不经 `ss` 解析时执行。
作用：输出十六进制地址与状态码，`st=0A` 表示 LISTEN，地址为小端十六进制。

`cat /proc/net/udp > <OUT>/proc_net_udp.txt`
条件：需要保留 UDP 套接字内核视图时执行。
作用：与 TCP 表格式相同，`st=07` 表示未连接的 UDP 套接字。

`uptime > <OUT>/uptime.txt`
条件：采集现场基线时顺带记录。
作用：输出当前时间、运行时长、登录数与平均负载，可用于判断最近是否重启。

`grep -E 'MemTotal|MemFree|MemAvailable' /proc/meminfo > <OUT>/meminfo.txt`
条件：需要记录内存总量与可用量时执行。
作用：`-E` 用扩展正则同时匹配三行内存指标，写入 `<OUT>/meminfo.txt`。

## 模块、挂载与已删除打开文件

`lsmod > <OUT>/lsmod.txt`
条件：活体排查可疑内核模块或采集模块基线时执行。
作用：列出已加载模块名、大小与被引用计数，数据来自 `/proc/modules`。

`findmnt -rn > <OUT>/mounts.txt`
条件：需要当前挂载树、排查挂载点或隐藏目录时执行。
作用：`-r` 原始格式避免树状字符，`-n` 不打印表头。

`lsof +L1 2>/dev/null | head -20 > <OUT>/deleted_open.txt`
条件：怀疑文件已删除但仍被进程占用时执行；非 root 只能看到当前用户进程。
作用：`+L1` 选择链接数为 1 以下（已删除）的打开文件，`2>/dev/null` 屏蔽无权限噪声。

## 内存镜像采集（文档核对，未执行）

`sudo avml <OUT>/mem.lime`
条件：目标为真实 Linux 主机且具备 root 权限；无需加载内核模块。
作用：AVML 读取物理内存并输出 LiME 兼容格式到 `<OUT>/mem.lime`，Volatility 3 可用 `linux` 层解析。

`sudo insmod ./lime.ko "path=<OUT>/mem.lime format=lime"`
条件：已按当前内核版本编译匹配的 LiME 模块，且内核允许加载外部模块。
作用：`path=` 指定输出镜像，`format=lime` 指定 LiME 格式；模块加载失败时见失败分支。

`sudo rmmod lime`
条件：LiME 模块已成功加载并完成采集后执行。
作用：卸载 `lime` 模块，恢复内核模块状态。

判读：`ss -lntup` 与 `/proc/net/tcp` 都只是采集瞬间的快照，采集后连接会变化，两者应取同一时间点。`/proc/net/tcp` 的 `local_address` 为十六进制小端，如 `0100007F:1538` 表示回环地址的 5432 端口。`+L1` 列出的已删但仍被进程打开的文件，是内存或磁盘中可恢复内容的线索。AVML 输出 LiME 兼容格式；LiME 需按目标内核编译对应模块，受限容器或不允许加载任意模块的环境无法做 Linux 内存镜像，需在真实 Linux 主机或可自控内核的虚拟机上执行。

## 预期输出与失败分支

- `insmod: ERROR: could not insert module ...: Operation not permitted` → 内核不允许加载外部模块（受限容器、启用 lockdown 的发行版）；改用 AVML 或在允许的目标上采集。
- 读取 `/proc/kcore` 权限被拒 → 非 root 或内核限制；`/proc/kcore` 不是常规镜像，不能直接交给 Volatility。
- 内存镜像文件为 0 字节 → 输出路径被占用或权限不足；更换目录并检查 `dmesg` 尾部。
- 没有 root 时只能拿到 `/proc` 快照：说明本次仅能完成活体快照，无法采集内存镜像。
- `/proc/net/tcp` 第 4 列不是 `0A` → 该条不是监听套接字，按状态码区分 ESTABLISHED、TIME_WAIT 等。

## 对应检测观测

- `avml` 或 LiME 读取物理内存会留下高磁盘写入与大量内存读取行为，采集前应记录时间窗。
- 加载内核模块（`insmod`）本身是持久化排查的关注点，取证行为需与时间线中的可疑模块区分。

## 来源与许可

- 命令来自 `ps`、`ss`、`lsof`、`findmnt` 与 `/proc` 的 Kali 实测；AVML（MIT）与 LiME（GPL-2.0）命令形态对照官方文档，未执行。本页项目自行补写，许可 MIT。
