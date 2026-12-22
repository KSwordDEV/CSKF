# tcpdump 抓包基础（R-PROTO-01）

- 服务：tcpdump 抓包 ｜ 端口：— ｜ 动作：列出接口、写 pcap、读 pcap 与计数排错 ｜ 工具：`tcpdump`、`capinfos` ｜ 适用系统与版本：Linux，tcpdump 4.99.x（libpcap 1.10+） ｜ 前提：抓包需 `CAP_NET_RAW`（root 或 setcap），读 pcap 只需读权限 ｜ 占位符：`<IFACE>`、`<PCAP>`、`<OUT.pcap>`、`<COUNT>`、`<FILTER>`、`<PORT>` ｜ 证据状态：靶场实测

## 列出接口并确认权限

`tcpdump -D`
条件：开始抓包前确认可用的抓包接口时使用。
作用：`-D` 列出可抓包接口；`-i any` 是伪接口，回环场景下与 `-i lo` 抓到的内容相同。
`tcpdump -i <IFACE> -c 1 2>&1 | head -2`
条件：用普通用户确认当前权限是否足够时使用。
作用：`-i` 指定接口，`-c 1` 只抓 1 个包，`2>&1` 合并报错；输出 `You don't have permission to perform this capture on that device ... CAP_NET_RAW may be required` 说明是权限问题而非接口不存在，需换 root 或给二进制加 capability。
`sudo tcpdump -i <IFACE> -nn -c <COUNT> 'tcp port <PORT>'`
条件：具备 root/sudo 时实时抓取若干包并打印时使用。
作用：`-nn` 不解析主机名与端口名，`-c` 限定包数，末尾 BPF 只保留指定 TCP 端口流量；Ctrl-C 结束。

## 写 pcap 文件

`sudo tcpdump -i <IFACE> -s 0 -U -w <OUT.pcap> 'tcp or udp or icmp' &`
条件：需要完整留存流量、后台持续抓包时使用。
作用：`-s 0` 抓完整包不截断，`-U` 逐包写入内核缓冲便于边抓边读，`-w` 写 pcap 文件，`&` 放后台运行。
`sudo kill -INT %1`
条件：抓包结束或达到目标后，在同一 shell 对后台任务发送信号。
作用：`-INT` 发送 SIGINT 让 tcpdump 优雅退出并刷新缓冲区；直接强制杀死可能丢失缓冲数据。

判读：抓包后用 `capinfos <OUT.pcap>` 复核包数、文件大小、起止时间与时长；多接口合并或边抓边写时 `Strict time order` 可能为 False，不表示文件损坏。

## 读 pcap 并限定显示内容

`tcpdump -nn -r <PCAP> -c 10`
条件：需要读 pcap 并只看前若干个包时使用。
作用：`-r` 读文件，`-nn` 保留数字地址与端口，`-c 10` 只显示前 10 个包。
`tcpdump -nn -q -r <PCAP> -c 5`
条件：只需要精简的首尾摘要行时使用。
作用：`-q` 精简输出，其余同上。
`tcpdump -tttt -nn -r <PCAP> -c 3`
条件：需要完整日期时间、便于与日志对齐时使用。
作用：`-tttt` 在每行前打印完整日期时间。

判读：首行形如 `reading from file <PCAP>, link-type EN10MB (Ethernet), snapshot length ...`；`Flags [S]` 是 SYN、`[S.]` 是 SYN-ACK、`[.]` 是 ACK、`[P.]` 带数据、`[F.]` 结束；`length 0` 的握手包没有载荷。

## 计数与常见误用

`tcpdump -nn -r <PCAP> '<FILTER>' 2>/dev/null | wc -l`
条件：只需要过滤后的包数、不打印内容时使用。
作用：`2>/dev/null` 丢弃 stderr 提示，`wc -l` 统计匹配行数即包数。
`tcpdump -nn -r <PCAP> 'tcp port' 2>&1 | tail -2`
条件：怀疑过滤表达式写错、需要看解析报错时使用。
作用：故意给出不完整表达式，`2>&1` 合并 stderr 后用 `tail -2` 查看末尾；输出 `tcpdump: can't parse filter expression: syntax error`。写错表达式时 tcpdump 仍可能以 0 退出，不能只看退出码。

## 失败输出与下一分支

- `You don't have permission to perform this capture on that device ... CAP_NET_RAW may be required` → 用 `sudo`，或 `sudo setcap cap_net_raw,cap_net_admin+eip $(command -v tcpdump)`。
- `tcpdump: can't parse filter expression: syntax error` → 过滤表达式引号被 shell 吃掉或语法错误，先单测 `tcpdump -d '<FILTER>'` 看编译结果；正确写法见 [BPF过滤.md](BPF过滤.md)。
- `reading from file ... link-type EN10MB` 后面没有包 → 抓包时用了不匹配的接口（如容器/`any`），回到 `tcpdump -D` 确认接口名。
- 需要轮转、远程抓包和合并文件见 [抓包轮转.md](抓包轮转.md)。

## 对应检测观测

- 抓包本身在主机上会创建 `AF_PACKET` socket，审计/eBPF 可见带 `CAP_NET_RAW` 的进程；同一时期内若抓包与网络异常告警相关，应纳入排查。
- pcap 是取证原始材料：写入后记录 `SHA256` 与 `capinfos` 元数据（见 [样本脱敏.md](样本脱敏.md)）。

## 来源与许可

- 命令来自 tcpdump 4.99.x 实测与 `man tcpdump`；libpcap/tcpdump 为 BSD 许可；卡片为项目补写，MIT 许可。
- 机制参考 [tcpdump与过滤表达式](../tcpdump与过滤表达式/README.md)。
