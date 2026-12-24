# tshark 读取与统计（R-PROTO-04）

- 服务：tshark 读取与统计 ｜ 端口：— ｜ 动作：按显示过滤器挑包、协议分层统计与会话/端点/HTTP 统计 ｜ 工具：`tshark` ｜ 适用系统与版本：Linux，TShark 4.2–4.6 ｜ 前提：可读的 pcap；读取本身不需要 root，以 root 运行会打印 `Running as user "root" ...` 警告 ｜ 占位符：`<PCAP>`、`<PORT>`、`<A>`、`<B>`、`<DST>`、`<SRC>` ｜ 证据状态：靶场实测

## 读取与按显示过滤器挑包

`tshark -r <PCAP> -c 5`
条件：快速查看 pcap 前几个包的摘要时使用。
作用：`-r` 读文件，默认一行一包打印摘要，`-c 5` 只读前 5 包。
`tshark -r <PCAP> -Y 'http.request' -T fields -e frame.number -e http.request.method -e http.host -e http.request.uri`
条件：只显示 HTTP 请求包并取关键字段时使用。
作用：`-Y` 是显示过滤器（Wireshark 语法，不是 BPF），`-T fields` 配合 `-e` 逐字段输出。
`tshark -r <PCAP> -f 'tcp port <PORT>' -Y 'tls.handshake.type == 1' -c 2`
条件：需要同时应用捕获过滤与显示过滤时使用。
作用：`-f` 是 BPF 捕获过滤（读文件时同样生效），`-Y` 是显示过滤；示例只保留指定端口的 ClientHello，`-c 2` 取 2 条。

判读：摘要行形如 `1 0.000000 <SRC> → <DST> TCP ... [SYN]`、`4 ... HTTP ... GET / HTTP/1.1`；`-T fields` 按 `-e` 顺序输出（如帧号、方法、Host、URI）。

## 协议分层统计

`tshark -r <PCAP> -q -z io,phs`
条件：需要看各协议层次的包数/字节数时使用。
作用：`-q` 静默模式只输出统计，`-z io,phs` 给出协议层次树。
`tshark -r <PCAP> -q -z io,stat,0`
条件：需要总包数与字节数时使用。
作用：`-z io,stat,0` 的 `0` 表示整个时间轴不切分，输出总帧数与字节数。

判读：协议层次树形如 `frame`、`tcp`、`http`、`tls`、`websocket`、`dns`、`nbss`（下挂 `smb`/`smb2`/`dcerpc`/`srvsvc`）、`ssh` 各层计数；同一批流量在不同层各算一次，所以各层包数之和大于 `frame`；`nbss` 下挂 SMB1/2/DCE-RPC 是 SMB 在 NetBIOS 会话服务上承载的正常层次。

## 会话、端点与 HTTP 请求统计

`tshark -r <PCAP> -q -z conv,tcp`
条件：需要查看 TCP 会话表（两端、帧数、字节数、起止时间）时使用。
作用：`-z conv,tcp` 按会话汇总双向帧数、字节数与持续时间。
`tshark -r <PCAP> -q -z endpoints,ip`
条件：需要按 IP 端点汇总流量时使用。
作用：`-z endpoints,ip` 输出各端点的收发帧数与字节数。
`tshark -r <PCAP> -q -z http,req,tree`
条件：需要 HTTP 请求按主机、URI 分布时使用。
作用：`-z http,req,tree` 以树形结构统计主机与 URI 的请求数。

判读：`conv,tcp` 每行形如 `<A>:<port> <-> <B>:<port> N frames M bytes duration T`，可据此挑出异常长连接或大流量会话。

## 预期输出与失败分支

- `tshark: The file "..." isn't a capture file in a format TShark understands.` → 文件不是 pcap/pcapng 或已损坏。
- `-f` 里的表达式报 `Invalid capture filter` → 那是 BPF 语法；`-Y` 才是显示过滤器，两者不要混用。
- `-z http_host,tree` 在本版本无输出 → 用 `-z http,req,tree` 或 `-T fields -e http.host` 聚合。
- 需要提字段、导出 JSON/CSV 见 [tshark字段提取.md](tshark字段提取.md)；需要还原会话流见 [流跟踪与重组.md](流跟踪与重组.md)。

## 对应检测观测

- `io,phs` 的协议异常（例如出现预期外的 `dns_tcp` 或 `websocket`）可作为初筛信号；Suricata 的 `stats.log` 提供同类计数（见 [SuricataEVE.md](SuricataEVE.md)）。
- 统计前先确认抓取时长与包率（`capinfos`），避免把低流量误判为“无通信”。

## 来源与许可

- 命令来自 Wireshark/TShark 4.6.x 实测与 `man tshark`；Wireshark 为 GPL-2.0；卡片为项目补写，MIT 许可。
