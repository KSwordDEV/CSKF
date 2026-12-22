# 抓包过滤表达式（R-PROTO-02）

- 适用系统与版本：Linux；实测 tcpdump 4.99.6（libpcap 1.11.0，Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：同一份 pcap 或网卡接口；过滤表达式（BPF）在抓包时作用于内核，在 `-r` 时作用于读取流。
- 占位符：`<IFACE>`、`<PCAP>`、`<PORT>`、`<HOST>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run2.txt` 第 10–56 行）。

## 按主机、网络与端口过滤

```bash
# port 匹配源或目的端口；host 匹配 IPv4/IPv6 地址；net 匹配网段（CIDR）
tcpdump -nn -r <PCAP> 'port 18080'
# not 组合：排除某个端口，只看其余流量
tcpdump -nn -r <PCAP> 'host 127.0.0.1 and not port 18080'
# portrange 匹配端口区间（包含两端）
tcpdump -nn -r <PCAP> 'portrange 18080-18443' | wc -l
# net 网段写法
tcpdump -nn -r <PCAP> 'net 127.0.0.1/32 and tcp'
```

实测：`portrange 18080-18443` 计数为 `110`（`raw/run2.txt:31-32`）；`host 127.0.0.1 and not port 18080` 输出 18443 的 TLS 流量（`raw/run2.txt:16-21`）：

```text
13:57:15.200531 IP 127.0.0.1.56824 > 127.0.0.1.18443: Flags [S], ...
13:57:15.208076 IP 127.0.0.1.56824 > 127.0.0.1.18443: Flags [P.], ... length 1675
```

判读：`length 1675` 是 TLS ClientHello/ServerHello 这一批次数据；`-i lo` 上同一会话会出现双向两行。

## 按 TCP 标志位过滤

```bash
# tcpflags 位运算：只保留 SYN/FIN/RST 之一置位的包
tcpdump -nn -r <PCAP> 'tcp[tcpflags] & (tcp-syn|tcp-fin|tcp-rst) != 0'
# 只看 SYN（建连发起）包
tcpdump -nn -r <PCAP> 'tcp[tcpflags] & tcp-syn != 0 and tcp[tcpflags] & tcp-ack == 0'
```

实测输出（`raw/run2.txt:22-30`）同时包含 `Flags [S]`、`[S.]`、`[F.]`；加 `tcp-ack == 0` 可把 SYN-ACK 排除在外。

## 按协议与载荷内容过滤

```bash
# udp 端口 53 的 DNS 查询与应答
tcpdump -nn -r <PCAP> 'udp port 53'
# ICMP（本批回环流量无 ICMP，计数 0）
tcpdump -nn -r <PCAP> 'icmp' | wc -l
# 只匹配 HTTP GET 的 ASCII 写法：取 TCP 载荷前 4 字节与 "GET " 比较
tcpdump -A -nn -r <PCAP> 'tcp port 18080 and tcp[((tcp[12:1] & 0xf0) >> 2):4] = 0x47455420'
```

实测 DNS 输出（`raw/run2.txt:33-37`）：

```text
13:57:17.171629 IP 127.0.0.1.56134 > 127.0.0.1.53: 25524+ [1au] A? lab.local. (50)
13:57:17.177033 IP 127.0.0.1.53 > 127.0.0.1.56134: 25524* 0/1/1 (112)
```

`25524+` 的 `+` 表示期望递归，`A?` 是查询类型；应答 `0/1/1` 是 answer/authority/additional 计数。

## 过滤表达式编译与排错

```bash
# -d 只把表达式编译成 BPF 指令并打印，不发包、不读文件
tcpdump -d 'tcp port 18080'
# -dd 以 C 结构体形式打印
tcpdump -dd 'port 53'
```

## 失败输出与下一分支

- `syntax error` → 检查 `not`/`and`/`or` 优先级和括号；`tcp[tcpflags]` 必须是字节下标写法，写 `tcp.flags` 不认。
- 引号被 shell 展开 → 单引号包住整个表达式，不要在双引号里写 `$`。
- `-A` 看不到 HTTP 正文 → 抓包时用了 `-s` 截断，或包在 TLS 里；后者无法用 BPF 匹配明文，只能看 TLS 元数据（见 [tshark读取.md](tshark读取.md)）。
- 与 Wireshark 显示过滤器语法完全不同，不要把 `http.request.method == "GET"` 写在 tcpdump 里（见 [显示过滤器.md](显示过滤器.md)）。

## 对应检测观测

- 常见告警规则以协议字段为条件（如 Suricata 的 `http.uri`/`dns.query`），抓包阶段可先用 BPF 粗筛再交给 IDS 精匹配；见 [Suricata运行.md](Suricata运行.md)。
- 若现场只能抓到 SYN 没有 SYN-ACK，可结合防火墙日志判断是否被中间设备丢弃。

## 来源与许可

- 语法来自 `pcap-filter(7)` man 页与 tcpdump 4.99.6 实测；BPF 编译器为 libpcap（BSD 许可）。
- 原始输出在 `work/redteam/lab-20261226/raw/run2.txt`（本地）。
