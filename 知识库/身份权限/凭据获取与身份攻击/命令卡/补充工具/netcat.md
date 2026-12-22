# netcat / ncat 传输与监听（R-TOOL-05）

- 服务：netcat / ncat TCP 传输、监听与端口探测 ｜ 端口：`<PORT>`（自定义） ｜ 动作：监听接收文件、发送文件、监听执行命令与单端口连通性判断 ｜ 工具：`nc`（nc.traditional）、`ncat` ｜ 适用系统与版本：Linux；netcat-traditional 1.10-5x（Debian 打包）、nmap ncat 7.9x ｜ 前提：两端网络可达；发送端与监听端地址/端口匹配 ｜ 占位符：`<PORT>`、`<HOST>`、`<RECV_FILE>`、`<SEND_FILE>` ｜ 证据状态：靶场实测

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

## 来源与许可

- netcat-traditional 1.10-5x（Debian 打包）、nmap ncat 7.9x，均为 GPL-2.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
