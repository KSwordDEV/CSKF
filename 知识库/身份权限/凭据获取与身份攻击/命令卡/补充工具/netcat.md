# netcat / ncat 传输与监听（R-TOOL-05，含 R-KALI-138 补写）

- 服务：netcat / ncat 的 TCP/UDP 传输、监听、TLS 监听与端口探测 ｜ 端口：`<PORT>`（自定义） ｜ 动作：监听接收文件、发送文件、监听执行命令、TLS 监听与连接、单端口连通性判断 ｜ 工具：`nc`（netcat-traditional / netcat-openbsd）、`ncat` ｜ 适用系统与版本：Linux；netcat-traditional 1.10-5x、netcat-openbsd 1.239-1、nmap ncat 7.993（Kali 包 7.993-0kali1，man 与源码核对） ｜ 前提：两端网络可达；发送端与监听端地址/端口匹配；TLS 分支需证书或信任文件，且只在授权靶场开放监听 ｜ 占位符：`<PORT>`、`<HOST>`、`<RECV_FILE>`、`<SEND_FILE>`、`<CERT>`、`<KEY>`、`<CA_FILE>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-138 补写；原 R-TOOL-05 段落保留原靶场实测）

## 文件传输与监听

`nc -l -p <PORT> > <RECV_FILE> &`
条件：在接收端监听端口并把收到的内容写入 `<RECV_FILE>` 时使用（nc.traditional）；后台运行。
作用：`-l` 监听、`-p` 指定端口（nc.traditional 的监听必须写成 `-l -p <PORT>`，不能写 `-l <PORT>`）；`> <RECV_FILE>` 保存接收数据，`&` 转入后台。
`nc -w 2 <HOST> <PORT> < <SEND_FILE>`
条件：向监听端发送文件内容时使用。
作用：`-w 2` 设置连接/收尾超时为 2 秒，在 stdin 结束或收完后及时退出，避免连不上时一直挂起；`< <SEND_FILE>` 把文件作为输入。

## 命令执行差异

`ncat -l <HOST> <PORT> --exec '/bin/echo hello'`
条件：需要 ncat 在收到连接时执行指定程序时使用（nc.traditional 不支持这种 `--exec` 写法）。
作用：`-l` 监听，`--exec` 把连接作为指定程序的 stdin/stdout 执行；ncat 还提供 `-c, --sh-exec`（经 `/bin/sh`）与 `-e, --exec`、`--lua-exec`。
`nc -h 2>&1 | grep -E '^  -' | head -20`
条件：确认当前系统默认的 `nc` 是哪种实现及其支持选项时使用。
作用：`-h` 打印帮助到 stderr，`2>&1` 合并后按行筛选选项，`head -20` 只取前 20 行。nc.traditional 帮助中 `-c` 为 `shell commands as '-e'; use /bin/sh to exec`（等价于其他实现的 `-e`），没有通用 `-e`。

## 端口判断

`ncat -vz <HOST> <PORT>`
条件：判断单个 TCP 端口是否开放时使用。
作用：`-v` 输出详细结果、`-z` 零 I/O 只探测不传输。开放时输出 `Ncat: Connected to <HOST>:<PORT>.`；关闭时 `Ncat: Connection refused.` 且退出码为 1。`-z` 一次只能给一个端口，给多个会报 `Ncat: Got more than one port specification: ... QUITTING.`；多端口探测见 [协议命令卡/端口连通性.md](../../../../网络流量/协议命令卡/端口连通性.md)。

## 预期输出与失败分支

- `nc: Address already in use`：端口被占用，换端口或先用 `ss -lntp` 查占用。
- 监听端没有收到数据：发送端未连上（未加 `-w` 时可能一直等待），加 `-v` 看报错并设置 `-w`；检查 `<HOST>` 与 `<PORT>` 是否对应监听端。
- `Connection refused`：监听端未启动或端口写错；`filtered` 场景（防火墙丢包）表现为超时而非拒绝。
- 需要 TLS/UDP 转发或更复杂的监听执行：改用 `socat`，见 [socat.md](socat.md)。
- 不同发行版默认 `nc` 可能指向 openbsd 或 traditional 实现，`-e/-c` 行为不一致；脚本中先按上面的帮助命令确认实现。

## 对应检测观测

- 非常规端口的长连接上传/下载（单向大流量）是常见外传特征。
- 进程命令行出现 `nc -l -p`、`ncat --exec` 可被 EDR/进程审计直接记录；监听端口可由 `ss -lntp` 发现。

## TLS 监听与连接（ncat）

`ncat --ssl -l <HOST> <PORT> --exec '/bin/sh'`
条件：需要让 ncat 以 TLS 服务端监听、并在每次连接上执行命令时使用；仅限授权靶场，`--exec` 等于把 shell 交给任何连上来的人。
作用：`--ssl` 在监听模式下接受 TLS 连接（UDP 模式则启用 DTLS）；`-l` 监听，`<HOST>` `<PORT>` 是绑定地址，位置参数可省略；`--exec` 把连接接到程序的标准输入输出。
`ncat --ssl -l <HOST> <PORT> --ssl-cert <CERT> --ssl-key <KEY> --sh-exec 'echo ok'`
条件：需要指定自己的证书与私钥、而不是用 ncat 内置证书时使用。
作用：`--ssl-cert` 与 `--ssl-key` 是监听侧 PEM 证书和私钥；`--sh-exec` 经 `/bin/sh -c` 执行、可用 shell 语法，`--exec` 不经 shell、要写可执行文件路径。
`ncat --ssl-verify <HOST> <PORT>`
条件：作为客户端连接 TLS 服务、并要求校验证书链与域名时使用。
作用：`--ssl-verify` 在客户端模式等价于 `--ssl` 加证书校验，默认信任 ncat 自带 `ca-bundle.crt` 与系统信任库；自签测试用 `--ssl-trustfile <CA_FILE>` 指定信任文件，用了它就不再使用默认证书。
`ncat -u -l <PORT>`
条件：需要 UDP 监听（无连接、按数据报收）时使用。
作用：`-u` 改用 UDP；与 `-k` 连用时监听套接字不 connect，可收多个来源的数据报（openbsd nc 的 `-k -u` 语义相同）。
`nc -lvnp <PORT>`
条件：在 openbsd 版 nc 上快速起监听并保留详细输出时使用。
作用：`-l` 监听、`-v` 详细、`-n` 不做 DNS 解析、`-p` 指定监听端口（openbsd 的 `-p` 是源端口，在 `-l` 下即监听端口）；`-l` 与 `-z`、`-x` 互斥，`-w` 在监听模式下被忽略。

## 三种实现差异与勘误（R-KALI-138）

- openbsd nc 没有 `-c` 与 `-e`（man 原文 “There is no -c or -e option in this netcat”），要执行命令只能重定向文件描述符（mkfifo 三段式）或改用 ncat；因此 `nc -e /bin/sh` 只在 netcat-traditional 这类实现上成立，不能当成通用写法。
- 两个 `-z` 语义不同：ncat 的 `-z` 是建连后立即退出的零 I/O 模式，且**不允许写多个目标端口**；openbsd nc 的 `-z` 只探测监听守护进程，不能与 `-l` 同用，但可以给端口范围或列表（如 `20-30`）。
- ncat 监听模式的位置参数都可省略：省略 host 时监听所有 IPv4/IPv6 地址，省略 port 时默认 31337；`ncat -l <PORT>` 与 `ncat -l <HOST> <PORT>` 的绑定范围不同。
- 绑定地址要用位置参数：`-s` 是源地址且手册注明 “doesn't affect -l”，`-p` 是源端口；监听想限定地址就把 host 写在位置参数里，别用 `-s`。
- `--ssl` 只加密不校验；客户端要校验证书必须 `--ssl-verify`。`--ssl-cert`/`--ssl-key` 是监听侧证书与私钥；`--ssl-trustfile` 用来换信任链，一旦指定就不再使用 ncat 默认证书。
- `--exec`/`--sh-exec` 会给子进程加 `NCAT_REMOTE_ADDR`、`NCAT_REMOTE_PORT`、`NCAT_LOCAL_ADDR`、`NCAT_LOCAL_PORT`、`NCAT_PROTO` 环境变量，脚本里可直接用。
- 选项表里 `--ssl*` 全在 `#ifdef HAVE_OPENSSL` 内：构建时没启用 OpenSSL 的 ncat 根本没有这些选项，遇到 “unrecognized option” 先查构建。
- 许可更正（原卡来源行原文保留）：Kali 的 ncat 包来自 non-free 的 nmap，包内 `debian/copyright` 记 `License: nmap-GPL-2`（Nmap Public Source License，GPL-2 派生并带附加条款）；netcat-openbsd 是 BSD-3-Clause。原卡「均为 GPL-2.0」不准确，按包内 copyright 为准。

## 补写失败分支与检测观测（R-KALI-138）

- 明文客户端连 `--ssl` 监听（或 TLS 客户端连明文监听）：TLS 握手失败、连接被重置；先确认两端是否都带 `--ssl`。
- 自签证书 + `--ssl-verify` 未给 `--ssl-trustfile`：证书校验失败；测试环境用 `--ssl-trustfile <CA_FILE>` 指定自签 CA，或先用不带校验的 `--ssl` 确认链路。
- openbsd nc 的 `-l` 与 `-z`、`-x` 互斥，`-w` 在监听模式下被忽略；把 `-w` 当成监听超时会白等。
- `nc -e` 在 openbsd nc 上直接是未知选项（进程报错退出）；要命令执行改用 `ncat --exec`/`--sh-exec`，或按 man 的 mkfifo 写法。
- `-z` 一次给多个端口：ncat 报 `Got more than one port specification` 并退出；批量端口用 openbsd nc 的端口范围或专用扫描工具。
- 检测观测：监听端口可由 `ss -lntp` 发现；进程命令行出现 `ncat --ssl -l`、`--exec`、`--sh-exec` 会被 EDR/进程审计记录；TLS 监听在流量上先出现 ClientHello，自签证书表现为 issuer 与 subject 相同、无上级链，可据证书与 JA3 特征区分 `ncat --ssl` 与明文 `nc -lvnp`。

## 来源与许可

- netcat-traditional 1.10-5x（Debian 打包）、nmap ncat 7.9x，均为 GPL-2.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
- 补写来源（R-KALI-138）：Kali `ncat` `7.993-0kali1`（`pool/main/n/nmap/ncat_7.993-0kali1_amd64.deb`，SHA-256 `53360082781e9ed77d30f9c5e1e43fcc43dc29e23b0bb66bc342f94234f2ccbe`）包内 `ncat.1` 与 `ncat_main.c` 选项表；Kali `netcat-openbsd` `1.239-1`（`pool/main/n/netcat-openbsd/netcat-openbsd_1.239-1_amd64.deb`，SHA-256 `1523a02c5ab22585c65f2b363e53615550a471d8fd1a9091219513102fa0ff20`）包内 `nc.1`；取得 2026-12-30 UTC；仅静态核对，未建立监听、未连接任何目标、未执行远程命令；ncat 许可为 Nmap Public Source License（包内 `License: nmap-GPL-2`），netcat-openbsd 为 BSD-3-Clause，项目补写部分采用 MIT。
