# 打开文件与端口对应（R-LDIAG-03）

- 适用系统与版本：Linux；实测 lsof、fuser、ss（iproute2-7.2.0）（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：普通用户能看到自己的进程与套接字；看其他用户或系统服务需要 root（或相应 ptrace 权限）。
- 占位符：`<PID>`、`<PORT>`、`<PROC_NAME>`。
- 证据状态：靶场实测（`work/redteam/lab-20261225/raw/run1.txt` 第 142–195 行）。

## 按网络列表找进程

```bash
# -n 不解析主机名/服务名；-P 不解析端口名为服务名；-i 只看网络文件
lsof -nP -i
# 只看某个 TCP 端口的监听者
lsof -nP -iTCP:<PORT> -sTCP:LISTEN
```

实测（靶场在本机 `127.0.0.1:18080` 起了 `python3 -m http.server`）：

```text
COMMAND   PID       USER FD   TYPE DEVICE SIZE/OFF NODE NAME
python3 24195 WangWei-CM 3u  IPv4 264423      0t0  TCP 127.0.0.1:18080 (LISTEN)
```

## 按进程找它持有的文件与目录

```bash
# -p 指定 PID；输出里的 cwd/rtd/txt/mem/DEL 帮助判断进程工作目录、二进制与已加载库
lsof -p <PID>
# -c 按进程命令名匹配（-nP 同样用于减少解析）
lsof -c <PROC_NAME> -nP -i
```

实测 `lsof -p` 开头（注意 9p 文件系统警告）：

```text
python3 24195 WangWei-CM cwd    DIR   8,48     4096  16985 /tmp/lab-20261225/work
python3 24195 WangWei-CM txt    REG   8,48  8264008 192276 /usr/bin/python3.14
python3 24195 WangWei-CM mem    REG   8,48   207024  35154 /usr/lib/x86_64-linux-gnu/liblzma.so.5.8.4
```

WSL 会打印 `lsof: WARNING: can't stat() 9p file system /mnt/f`，这是挂载的 Windows 盘不可 stat，对 `/proc` 无关结果可忽略。

## 用 ss 核对监听与归属

```bash
# -t/-u 选 TCP/UDP；-l 监听；-n 数值；-p 显示进程（内核维护的 socket 归属）
ss -tulpn
# 只筛某个端口
ss -lntp | grep <PORT>
# 看已建立连接（无筛选时列出全部 ESTABLISHED）
ss -tn state established
```

实测 `ss -tulpn` 节选：

```text
tcp   LISTEN 0      200        127.0.0.1:5432       0.0.0.0:*
tcp   LISTEN 0      5          127.0.0.1:18080      0.0.0.0:*    users:(("python3",pid=24195,fd=3))
```

## 用 fuser 定位占用端口的进程

```bash
# -n tcp 按 TCP 端口查找；-v 输出 USER/PID/ACCESS/COMMAND 详细表
fuser -n tcp <PORT>
fuser -v -n tcp <PORT>
# -m 列出使用该挂载点的进程（占用目录导致 umount 失败时排查）
fuser -m /tmp
```

实测：`18080/tcp: 24195` 与 `WangWei-CM 24195 F.... python3`，其中 `F` 表示打开文件、`c` 当前目录、`e` 在运行、`r` 根目录。

## 验证释放

```bash
# 结束进程后再查；无输出表示端口已释放（fuser 无输出时返回码非 0）
kill <PID>
ss -lntp | grep <PORT>; echo "ss_rc=$?"
lsof -nP -iTCP:<PORT>
```

实测 kill 后 `ss -lntp | grep 18080` 无输出、`ss_rc=1`。

## 失败输出与下一分支

- `lsof` 不打印进程列（部分列显示 `-`）：权限不足或套接字属于其他 namespace；切到 [命名空间与容器.md](命名空间与容器.md) 核对 net/pid namespace。
- `fuser` 输出 `18080/tcp:` 后面为空：端口已无人监听；有监听却看不到 PID 说明当前用户看不了对方进程。
- `ss -lntp` 的 `users:(...)` 字段缺失：普通用户对非本用户 socket 没有 `-p` 权限，用 `sudo ss -lntp` 复核，不要据此判断无归属。
- 进程名与预期不符（如 python 实际监听 8080）：先看 `ls -l /proc/<PID>/exe` 和 `cwd`（见 [进程与资源.md](进程与资源.md)）。

## 对应检测观测

- 端口归属是第一步；确认异常监听后看进程启动时间、父进程与可执行文件哈希（`stat` + `sha256sum`），对应 [Linux主机权限与内核基线](../安全基线/Linux主机权限与内核基线/README.md) 与 [进程状态](../进程状态/README.md)。
- 与已有机制篇 [用 ss 核对 TCP UDP 监听的绑定地址与所属进程](../基础与实践/用%20ss%20核对%20TCP%20UDP%20监听的绑定地址与所属进程.md) 互相印证。

## 来源与许可

- 命令来自 lsof、psmisc fuser、iproute2 ss 实测与各自 man 页（`man lsof`、`man fuser`、`man ss`）。
- 靶场配置与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）。
