# tshark 读取与统计（R-PROTO-04）

- 适用系统与版本：Linux；实测 TShark 4.6.9（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：可读的 pcap；读取本身不需要 root，但以 root 运行会打印 `Running as user "root" ...` 警告。
- 占位符：`<PCAP>`、`<FILTER>`、`<FIELD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run3.txt` 第 1–9 行、第 61–146 行；`raw/run9.txt` 第 1–15 行）。

## 读取与按显示过滤器挑包

```bash
# -r 读文件；默认打印一行一包的摘要；-Y 是显示过滤器（Wireshark 语法），不是 BPF
tshark -r <PCAP> -c 5
# 只显示 HTTP 请求包
tshark -r <PCAP> -Y 'http.request' -T fields -e frame.number -e http.request.method -e http.host -e http.request.uri
# 读取时同时应用捕获过滤（-f 是 BPF）与显示过滤（-Y）
tshark -r <PCAP> -f 'tcp port 18443' -Y 'tls.handshake.type == 1' -c 2
```

实测前 5 包（`run3.txt:4-9`）：

```text
    1   0.000000    127.0.0.1 → 127.0.0.1    TCP 74 56202 → 18080 [SYN] Seq=0 Win=65495 Len=0 ...
    4   0.000972    127.0.0.1 → 127.0.0.1    HTTP 145 GET / HTTP/1.1
```

HTTP 请求字段（`run3.txt:10-16`）：`4 GET 127.0.0.1:18080 /`、`24 GET 127.0.0.1:18080 /admin`、`44 POST 127.0.0.1:18080 /api`、`100 GET 127.0.0.1:18081 /ws`。

## 协议分层统计

```bash
# -q 静默模式只输出统计；-z io,phs 给各协议层次包数/字节数
tshark -r <PCAP> -q -z io,phs
# -z io,stat,0 给总包数与字节数（0 表示整个时间轴不切分）
tshark -r <PCAP> -q -z io,stat,0
```

实测（`run3.txt:61-123`）：

```text
frame   252  45859
tcp     240  44395
http     12   3192
tls      24  12310
websocket 4    305
dns       2    276
nbss     58  12581   (smb 4, smb2 52, dcerpc 4, srvsvc 2)
ssh      12   7071
```

判读：同一批流量在不同层各算一次，所以各层包数之和大于 `frame`；`nbss` 下挂 SMB1/2/DCE-RPC 是 SMB 在 NetBIOS 会话服务上承载的正常层次。

## 会话、端点与 HTTP 请求统计

```bash
# TCP 会话表：两端、帧数、字节数、起止时间
tshark -r <PCAP> -q -z conv,tcp
# 端点统计
tshark -r <PCAP> -q -z endpoints,ip
# HTTP 请求分布（主机、URI 计数）
tshark -r <PCAP> -q -z http,req,tree
```

实测 `conv,tcp`（`run3.txt:88-108`）摘要：`127.0.0.1:56824 <-> 127.0.0.1:18443 23 frames 6795 bytes duration 0.0218`；`127.0.0.1:45906 <-> 127.0.0.1:445 36 frames`。

## 失败输出与下一分支

- `tshark: The file "..." isn't a capture file in a format TShark understands.` → 文件不是 pcap/pcapng 或已损坏（`run7.txt:82-84`）。
- `-f` 里的表达式报 `Invalid capture filter` → 那是 BPF 语法；`-Y` 才是显示过滤器，两者不要混用。
- `-z http_host,tree` 在本版本无输出 → 用 `-z http,req,tree` 或 `-T fields -e http.host` 聚合。
- 需要提字段、导出 JSON/CSV 见 [tshark字段提取.md](tshark字段提取.md)；需要还原会话流见 [流跟踪与重组.md](流跟踪与重组.md)。

## 对应检测观测

- `io,phs` 的协议异常（例如出现预期外的 `dns_tcp` 或 `websocket`）可作为初筛信号；Suricata 的 `stats.log` 提供同类计数（见 [SuricataEVE.md](SuricataEVE.md)）。
- 统计前先确认抓取时长与包率（`capinfos`），避免把低流量误判为“无通信”。

## 来源与许可

- 命令来自 Wireshark/TShark 4.6.9 实测与 `man tshark`；Wireshark 为 GPL-2.0。
- 原始输出在 `work/redteam/lab-20261226/raw/run3.txt`（本地）。
