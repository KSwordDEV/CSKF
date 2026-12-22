# tcpdump 抓包基础（R-PROTO-01）

- 适用系统与版本：Linux；实测 tcpdump 4.99.6（libpcap 1.11.0，Kali GNU/Linux Rolling 2026.3，WSL2 内核 6.18.33.2-microsoft-standard-WSL2）。
- 前提：抓包需要对网卡有 `CAP_NET_RAW` 权限；通常以 `sudo` 运行，或给二进制加 `setcap cap_net_raw,cap_net_admin+eip`。本机实测普通用户直接对回环抓包会被拒（见下）。
- 占位符：`<IFACE>`、`<OUT.pcap>`、`<COUNT>`、`<FILTER>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run2.txt` 第 1–15 行、第 53–56 行；`raw/run7.txt` 第 6–31 行）。

## 列出接口并确认权限

```bash
# -D 列出可抓包接口；-i any 是伪接口，在回环场景下与 -i lo 抓到的内容相同
tcpdump -D
# 普通用户直接在回环抓包会被拒（本机实测）
tcpdump -i lo -c 1 2>&1 | head -2
# 以 root 抓 5 个包并实时打印（-nn 不解析主机名与端口名，-c 限定包数）
sudo tcpdump -i lo -nn -c 5 'tcp port 18080'
```

实测普通用户报错：

```text
tcpdump: lo: You don't have permission to perform this capture on that device (Attempt to create packet socket failed - CAP_NET_RAW may be required)
```

判读：该报错是权限问题而非接口不存在；给二进制加 capability 或换 root 即可。

## 写 pcap 文件

```bash
# -s 0 抓完整包（不截断）；-U 每个包立即写入内核缓冲，便于边抓边读；-w 写 pcap
# 后台运行并记录 PID，流量结束后用 -INT 优雅停止，才会把缓冲区刷盘
sudo tcpdump -i lo -s 0 -U -w /tmp/lab6/pcap/all.pcap 'tcp or udp or icmp' &
# 抓取结束
sudo kill -INT %1
```

实测：本批靶场在回环上跑完 HTTP/HTTPS/WebSocket/DNS/SMB/SSH 流量后抓得 252 个包，用 `capinfos` 复核（`raw/run2.txt:59-77`）：

```text
Number of packets:   252
File size:           49 kB
Capture duration:    5.989815 seconds
Earliest packet time: 2026-12-21 13:57:14.920418
Latest packet time:   2026-12-21 13:57:20.910233
```

## 读 pcap 并限定显示内容

```bash
# -r 读文件；-nn 保留数字；-c 10 只看前 10 个包
tcpdump -nn -r /tmp/lab6/pcap/all.pcap -c 10
# -q 精简输出（只看首尾摘要行）
tcpdump -nn -q -r /tmp/lab6/pcap/all.pcap -c 5
# -tttt 打印完整日期时间，便于和日志对齐
tcpdump -tttt -nn -r /tmp/lab6/pcap/all.pcap -c 3
```

实测头部（`raw/run2.txt:2-7`）：

```text
reading from file /tmp/lab6/pcap/all.pcap, link-type EN10MB (Ethernet), snapshot length 262144
13:57:14.920418 IP 127.0.0.1.56202 > 127.0.0.1.18080: Flags [S], seq 2741362721, win 65495, options [mss 65495,sackOK,TS val 2394068888 ecr 0,nop,wscale 10], length 0
13:57:14.920476 IP 127.0.0.1.18080 > 127.0.0.1.56202: Flags [S.], seq 2501513353, ack 2741362722, win 65483, options [mss 65495,sackOK,TS val 527557248 ecr 2394068888,nop,wscale 10], length 0
```

判读：`Flags [S]` 是 SYN、`[S.]` 是 SYN-ACK、`[.]` 是 ACK、`[P.]` 带数据、`[F.]` 结束；`length 0` 的握手包没有载荷。

## 计数与常见误用

```bash
# 用 wc -l 统计过滤后的包数（不打印内容）
tcpdump -nn -r /tmp/lab6/pcap/all.pcap 'portrange 18080-18443' 2>/dev/null | wc -l
```

实测输出 `110`（`raw/run2.txt:31-32`）。写错过滤表达式时，tcpdump 会给出解析错误但仍可能以 0 退出，不能只看退出码：

```bash
tcpdump -nn -r /tmp/lab6/pcap/all.pcap 'tcp port' 2>&1 | tail -2
```

```text
tcpdump: can't parse filter expression: syntax error
```

## 失败输出与下一分支

- `You don't have permission to perform this capture on that device ... CAP_NET_RAW may be required` → 用 `sudo`，或 `sudo setcap cap_net_raw,cap_net_admin+eip $(command -v tcpdump)`。
- `tcpdump: can't parse filter expression: syntax error` → 过滤表达式引号被 shell 吃掉或语法错误，先单测 `tcpdump -d '<FILTER>'` 看编译结果；正确写法见 [BPF过滤.md](BPF过滤.md)。
- `reading from file ... link-type EN10MB` 后面没有包 → 抓包时用了不匹配的接口（如容器/`any`），回到 `tcpdump -D` 确认接口名。
- 需要轮转、远程抓包和合并文件见 [抓包轮转.md](抓包轮转.md)。

## 对应检测观测

- 抓包本身在主机上会创建 `AF_PACKET` socket，审计/eBPF 可见带 `CAP_NET_RAW` 的进程；同一时期内若抓包与网络异常告警相关，应纳入排查。
- pcap 是取证原始材料：写入后记录 `SHA256` 与 `capinfos` 元数据（见 [样本脱敏.md](样本脱敏.md)）。

## 来源与许可

- 命令来自 tcpdump 4.99.6 实测与 `man tcpdump`；libpcap/tcpdump 为 BSD 许可。
- 靶场配置与原始输出在 `work/redteam/lab-20261226/`（本地，被 `.gitignore` 忽略）；机制参考 [tcpdump与过滤表达式](../tcpdump与过滤表达式/README.md)。
