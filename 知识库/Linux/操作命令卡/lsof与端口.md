# 打开文件与端口对应（R-LDIAG-03）

- 服务：Linux 本机网络套接字与进程（procfs/socket 表） ｜ 端口：`<PORT>`（本机监听端口） ｜ 动作：按网络列表、进程或端口查看打开文件与所有者，并用 ss/fuser 核对监听归属及释放 ｜ 工具：`lsof`、`ss`、`fuser`、`kill` ｜ 适用系统与版本：Linux；lsof、psmisc fuser、iproute2 ss（核对版本 iproute2 7.x） ｜ 前提：普通用户能看到自己的进程与套接字；查看其他用户或系统服务需 root 或相应权限 ｜ 占位符：`<PID>`、`<PORT>`、`<PROC_NAME>`、`<USER>` ｜ 证据状态：靶场实测

## 按网络列表找进程

`lsof -nP -i`
条件：列出本机全部网络套接字及其所属进程时使用。
作用：-n 不解析主机名，-P 不解析服务名，-i 只看网络文件；输出列含 COMMAND、PID、USER、FD、TYPE、NAME。
`lsof -nP -iTCP:<PORT> -sTCP:LISTEN`
条件：只看某个 TCP 端口的监听者时使用。
作用：-iTCP:<PORT> 限定协议与端口，-sTCP:LISTEN 只筛 LISTEN 状态；输出行如 `python3 <PID> <USER> 3u IPv4 ... TCP *:<PORT> (LISTEN)`，仅本机可达时 NAME 显示 `127.0.0.1:<PORT>`。

## 按进程找它持有的文件与目录

`lsof -p <PID>`
条件：需要看某进程打开的文件、工作目录、可执行文件与已加载库时使用。
作用：-p 指定 PID；输出中 `cwd`/`rtd`/`txt`/`mem` 分别表示工作目录、根目录、可执行文件与映射库，`DEL` 标记已删除但仍被打开的文件。
`lsof -c <PROC_NAME> -nP -i`
条件：按进程命令名筛选该进程的网络套接字时使用。
作用：-c 按命令名匹配，-nP 减少解析，-i 只看网络文件。lsof 若打印 `lsof: WARNING: can't stat() ...`，表示某个挂载文件系统不可 stat，与目标进程无关时可忽略；若警告指向目标路径，再排查该路径的挂载与权限。

## 用 ss 核对监听与归属

`ss -tulpn`
条件：集中查看 TCP/UDP 监听套接字及所属进程时使用。
作用：-t/-u 选 TCP/UDP，-l 只看监听，-p 显示进程，-n 数字显示地址端口；输出中 `users:(("python3",pid=<PID>,fd=3))` 给出归属进程。
`ss -lntp | grep <PORT>`
条件：只筛某个监听端口时使用。
作用：在 TCP 监听列表中按端口文本过滤；有输出即有监听，配合 -p 的 users 字段看进程。
`ss -tn state established`
条件：列出已建立的 TCP 连接时使用。
作用：-t 仅 TCP，-n 不解析，`state established` 过滤 ESTABLISHED 状态。

## 用 fuser 定位占用端口的进程

`fuser -n tcp <PORT>`
条件：由端口快速反查占用进程 PID 时使用。
作用：-n tcp 按 TCP 端口查找，输出 `<PORT>/tcp: <PID>`；无输出表示无人占用（返回码非 0）。
`fuser -v -n tcp <PORT>`
条件：需要用户名与精确命令名时使用。
作用：-v 输出 `USER PID ACCESS COMMAND` 详细表；ACCESS 位 `c` 当前目录、`e` 在运行、`f` 打开文件、`F` 以写方式打开、`r` 根目录、`m` 映射文件。
`fuser -m /tmp`
条件：排查目录被谁占用导致卸载失败时使用。
作用：-m 列出使用该挂载点所在文件系统的进程。

## 验证释放

`kill <PID>`
条件：确认测试进程需要停止并验证其端口释放时使用；仅对授权的测试进程操作。
作用：向 PID 发送 SIGTERM，进程退出后其监听套接字被内核关闭。
`ss -lntp | grep <PORT>; echo "ss_rc=$?"`
条件：确认端口不再监听时使用。
作用：grep 无匹配时 echo 输出 `ss_rc=1`，表示当前监听列表里没有该端口。
`lsof -nP -iTCP:<PORT>`
条件：进一步确认该端口已无套接字持有者时使用。
作用：无输出表示没有进程占用该 TCP 端口；有输出则按 PID/USER 复核是否为残留进程。

## 预期输出与失败分支

- `lsof` 不打印进程列或个别列显示 `-`：权限不足或套接字属于其他 namespace；切到 [命名空间与容器.md](命名空间与容器.md) 核对 net/pid namespace。
- `fuser` 输出 `<PORT>/tcp:` 后为空：端口已无人监听；有监听却看不到 PID，说明当前用户无权查看对方进程。
- `ss -lntp` 的 `users:(...)` 字段缺失：普通用户对其他用户的 socket 没有 `-p` 权限，用 `sudo ss -lntp` 复核，不要据此判断无归属。
- 进程名与预期不符（如 python 实际监听 8080）：先看 `ls -l /proc/<PID>/exe` 和 `cwd`（见 [进程与资源.md](进程与资源.md)）。

## 对应检测观测

- 端口归属是第一步；确认异常监听后看进程启动时间、父进程与可执行文件哈希（`stat` + `sha256sum`），对应 [Linux主机权限与内核基线](../安全基线/Linux主机权限与内核基线/README.md) 与 [进程状态](../进程状态/README.md)。
- 与已有机制篇 [用 ss 核对 TCP UDP 监听的绑定地址与所属进程](../基础与实践/用%20ss%20核对%20TCP%20UDP%20监听的绑定地址与所属进程.md) 互相印证。

## 来源与许可

- 命令来自 lsof、psmisc fuser、iproute2 ss 的 `man` 页（`man lsof`、`man fuser`、`man ss`）与隔离靶场实测。
- 项目补写部分采用 MIT 许可。
