# Linux 内存与进程采集（R-DFIR-03）

- 适用系统与版本：Linux；实测 Kali GNU/Linux Rolling 2026.3（WSL2 内核 6.18.33.2-microsoft-standard-WSL2）。LiME、AVML 在本机未安装，内存镜像采集部分为文档核对。
- 前提：`/proc` 可读即可做进程与网络快照；内存镜像需要内核模块或 `/dev/mem`，通常要 root 且受 `CONFIG_STRICT_DEVMEM`/内核锁定限制。
- 证据状态：`/proc` 快照为靶场实测（`work/redteam/lab-20261228/raw/run1.txt` 第 239–274 行）；LiME/AVML 部分为文档核对。

## 进程与网络状态快照（无需 root）

```bash
# 进程全表：PID、PPID、用户、状态、启动时间、命令行
ps -eo pid,ppid,user,stat,lstart,cmd --sort=-pid > /evidence/ps.txt
# 监听套接字与进程对应
ss -lntup > /evidence/ss.txt
# 内核视角的连接表（十六进制地址、状态码）
cat /proc/net/tcp > /evidence/proc_net_tcp.txt
cat /proc/net/udp > /evidence/proc_net_udp.txt
# 系统负载与启动时长
uptime > /evidence/uptime.txt
grep -E 'MemTotal|MemFree|MemAvailable' /proc/meminfo > /evidence/meminfo.txt
```

实测（`run1.txt:252-262`）：`ss -lntup` 给出 `udp UNCONN 0 0 127.0.0.1:53 ... users:(("named",pid=26430,...))`，即端口、地址、进程名、PID 一次拿全；`/proc/net/tcp` 第 4 列 `st=0A` 表示 LISTEN，`local_address` 是 `0100007F:1538` 这种十六进制小端形式（`0100007F` = `127.0.0.1`，`1538` = 5432）。

```bash
# 模块、挂载、打开的删除文件（活体排查看这里）
lsmod > /evidence/lsmod.txt
findmnt -rn > /evidence/mounts.txt
lsof +L1 2>/dev/null | head -20 > /evidence/deleted_open.txt
```

判读：`ss -lntup` 和 `/proc/net/tcp` 都是快照，采集后连接会变化；两者要打同一时间点。`lsof +L1` 列出已删但仍被进程打开的文件，是内存里能恢复的内容线索。

## 内存镜像采集（文档核对，未执行）

```bash
# AVML（Microsoft 开源，单二进制，无需加载内核模块）
sudo avml /evidence/mem.lime
# LiME（需要与当前内核匹配的 lime 模块；路径按发行版调整）
sudo insmod ./lime.ko "path=/evidence/mem.lime format=lime"
# 采集后卸载模块
sudo rmmod lime
```

判读：AVML 输出的是 LiME 兼容格式，Volatility 3 可用 `linux` 层加载；LiME 需要编译对应内核版本的模块，Kali/WSL 下内核版本变化快，模块不匹配会 `insmod: ERROR: could not insert module`。WSL2 内核不允许加载任意模块，因此**在 WSL 内做 Linux 内存镜像采集不可行**，需在真实 Linux 主机或可自控内核的虚拟机上做。

## 失败输出与下一分支

- `insmod: ERROR: could not insert module ...: Operation not permitted` → 内核不允许加载外部模块（WSL2、启用 lockdown 的发行版）；改用 AVML 或在允许的目标上做。
- `ls /proc/kcore` 权限被拒 → 非 root 或内核限制；`/proc/kcore` 不是常规镜像，别拿它直接喂 Volatility。
- 内存镜像文件 0 字节 → 工具把输出写到已被占用或权限不足的路径；换目录并检查 `dmesg | tail`。
- 没有 root 时只能拿到 `/proc` 快照：说明这次只能做活体快照，无法做内存储镜像。

## 对应检测观测

- `avml`/`lime` 读取物理内存会留下高磁盘写入与大内存读取行为，事后日志可能出现；采集前记录时间窗。
- 加载内核模块（`insmod lime.ko`）本身是持久化排查的关注点，取证行为要和时间线里的可疑模块区分开。

## 来源与许可

- `/proc` 与分析命令来自 Kali 实测（`run1.txt`）；AVML（MIT）与 LiME（GPL-2.0）命令形态对照官方文档，未在本机执行。本页项目自行补写，许可 MIT。
