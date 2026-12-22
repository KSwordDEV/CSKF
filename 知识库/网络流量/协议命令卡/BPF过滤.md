# 抓包过滤表达式（R-PROTO-02）

- 服务：tcpdump/libpcap 抓包过滤（BPF） ｜ 端口：—（过滤表达式使用 `<PORT>`、`<PORT_HI>`） ｜ 动作：用 BPF 表达式按主机、网段、端口、TCP 标志位与载荷筛选流量 ｜ 工具：`tcpdump`、`libpcap` ｜ 适用系统与版本：Linux，tcpdump 4.99.x（libpcap 1.11.x） ｜ 前提：可读的 pcap 或可抓包的接口；BPF 在抓包时作用于内核，`-r` 时作用于读取流 ｜ 占位符：`<PCAP>`、`<TARGET_IP>`、`<PORT>`、`<PORT_HI>` ｜ 证据状态：靶场实测

## 按主机、网络与端口过滤

`tcpdump -nn -r <PCAP> 'port <PORT>'`
条件：按端口粗筛 pcap 时使用。
作用：`-nn` 保留数字地址与端口；`port` 匹配源或目的端口。
`tcpdump -nn -r <PCAP> 'host <TARGET_IP> and not port <PORT>'`
条件：需要排除某端口、只看该主机其余流量时使用。
作用：`host` 匹配 IPv4/IPv6 地址，`not` 取反排除指定端口。
`tcpdump -nn -r <PCAP> 'portrange <PORT>-<PORT_HI>' | wc -l`
条件：统计端口区间内的包数时使用。
作用：`portrange` 匹配闭区间两端端口，`wc -l` 输出计数。
`tcpdump -nn -r <PCAP> 'net <TARGET_IP>/32 and tcp'`
条件：按网段（CIDR）叠加协议筛选时使用。
作用：`net` 匹配网段，`/32` 等价单主机，`and tcp` 只保留 TCP。

判读：`host ... and not port ...` 的输出只剩其他端口的会话（如另一端口上的 `Flags [S]` 与带载荷的 `Flags [P.] ... length N`）；`length` 为该方向 TCP 载荷长度，回环上同一会话会出现双向两行。

## 按 TCP 标志位过滤

`tcpdump -nn -r <PCAP> 'tcp[tcpflags] & (tcp-syn|tcp-fin|tcp-rst) != 0'`
条件：只关心建连/断开控制包时使用。
作用：`tcp[tcpflags]` 取 TCP 标志字节，与 SYN/FIN/RST 掩码按位与后非 0 即保留。
`tcpdump -nn -r <PCAP> 'tcp[tcpflags] & tcp-syn != 0 and tcp[tcpflags] & tcp-ack == 0'`
条件：只筛 SYN（未带 ACK 的建连发起）包时使用。
作用：`tcp-syn` 置位且 `tcp-ack` 未置位；可把 SYN-ACK（`Flags [S.]`）排除在外，只留 `Flags [S]`。

判读：不加 `tcp-ack == 0` 时输出会同时包含 `Flags [S]`、`[S.]`、`[F.]`。

## 按协议与载荷内容过滤

`tcpdump -nn -r <PCAP> 'udp port 53'`
条件：查看 DNS 查询与应答时使用。
作用：`udp port 53` 只保留 UDP 53 端口流量；查询行中 `+` 表示期望递归、`A?` 是查询类型，应答的 `0/1/1` 是 answer/authority/additional 计数。
`tcpdump -nn -r <PCAP> 'icmp' | wc -l`
条件：确认 pcap 中是否有 ICMP 时使用。
作用：`icmp` 匹配 ICMPv4 包，计数为 `0` 表示该 pcap 无 ICMP，不是命令出错。
`tcpdump -A -nn -r <PCAP> 'tcp port <PORT> and tcp[((tcp[12:1] & 0xf0) >> 2):4] = 0x47455420'`
条件：只匹配明文 HTTP GET（TCP 载荷前 4 字节为 `GET `）时使用。
作用：`-A` 以 ASCII 打印载荷；表达式用 TCP 头长度字段算出载荷起点，再取前 4 字节与 `0x47455420`（即 `GET `）比较。

## 过滤表达式编译与排错

`tcpdump -d 'tcp port <PORT>'`
条件：不确定表达式能否被 libpcap 编译时使用。
作用：`-d` 只把表达式编译成 BPF 指令并打印，不发包、不读文件。
`tcpdump -dd 'port 53'`
条件：需要把编译结果以 C 结构体形式嵌入程序时使用。
作用：`-dd` 以 C 结构体数组形式输出 BPF 指令。

## 失败输出与下一分支

- `syntax error` → 检查 `not`/`and`/`or` 优先级和括号；`tcp[tcpflags]` 必须是字节下标写法，写 `tcp.flags` 不认。
- 引号被 shell 展开 → 单引号包住整个表达式，不要在双引号里写 `$`。
- `-A` 看不到 HTTP 正文 → 抓包时用了 `-s` 截断，或包在 TLS 里；后者无法用 BPF 匹配明文，只能看 TLS 元数据（见 [tshark读取.md](tshark读取.md)）。
- 与 Wireshark 显示过滤器语法完全不同，不要把 `http.request.method == "GET"` 写在 tcpdump 里（见 [显示过滤器.md](显示过滤器.md)）。

## 对应检测观测

- 常见告警规则以协议字段为条件（如 Suricata 的 `http.uri`/`dns.query`），抓包阶段可先用 BPF 粗筛再交给 IDS 精匹配；见 [Suricata运行.md](Suricata运行.md)。
- 若现场只能抓到 SYN 没有 SYN-ACK，可结合防火墙日志判断是否被中间设备丢弃。

## 来源与许可

- 语法来自 `pcap-filter(7)` man 页与 tcpdump 4.99.x 实测；BPF 编译器为 libpcap（BSD 许可）；卡片为项目补写，MIT 许可。
