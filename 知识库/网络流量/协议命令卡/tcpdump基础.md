# tcpdump 抓包基础（R-PROTO-01，含 R-KALI-134 补写）

- 服务：tcpdump 抓包 ｜ 端口：— ｜ 动作：列出接口、写 pcap、读 pcap 与计数排错 ｜ 工具：`tcpdump`、`capinfos` ｜ 适用系统与版本：Linux，tcpdump 4.99.7（Kali 包 4.99.7-2，man 核对）、libpcap 1.10+ ｜ 前提：抓包需 `CAP_NET_RAW`（root 或 setcap），读 pcap 只需读权限；`-Z` 降权后输出文件须对目标用户可写 ｜ 占位符：`<IFACE>`、`<PCAP>`、`<OUT.pcap>`、`<COUNT>`、`<FILTER>`、`<PORT>`、`<USER>`、`<OUT.txt>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-134 补写；原 R-PROTO-01 段落保留原靶场实测）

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

## 预期输出与失败分支

- `You don't have permission to perform this capture on that device ... CAP_NET_RAW may be required` → 用 `sudo`，或 `sudo setcap cap_net_raw,cap_net_admin+eip $(command -v tcpdump)`。
- `tcpdump: can't parse filter expression: syntax error` → 过滤表达式引号被 shell 吃掉或语法错误，先单测 `tcpdump -d '<FILTER>'` 看编译结果；正确写法见 [BPF过滤.md](BPF过滤.md)。
- `reading from file ... link-type EN10MB` 后面没有包 → 抓包时用了不匹配的接口（如容器/`any`），回到 `tcpdump -D` 确认接口名。
- 需要轮转、远程抓包和合并文件见 [抓包轮转.md](抓包轮转.md)。

## 对应检测观测

- 抓包本身在主机上会创建 `AF_PACKET` socket，审计/eBPF 可见带 `CAP_NET_RAW` 的进程；同一时期内若抓包与网络异常告警相关，应纳入排查。
- pcap 是取证原始材料：写入后记录 `SHA256` 与 `capinfos` 元数据（见 [样本脱敏.md](样本脱敏.md)）。

## 实时载荷、链路头与管道（R-KALI-134 补写）

`sudo tcpdump -i <IFACE> -nn -l -X 'tcp port <PORT>' | tee <OUT.txt>`
条件：需要边抓边看明文/十六进制载荷、同时留一份文本时使用。
作用：`-l` 让 stdout 行缓冲，`-X` 在每包头部之后按十六进制加 ASCII 打印载荷（不含链路层头），`tee` 同时写屏幕与文件。
`sudo tcpdump -i <IFACE> -e -nn 'arp or icmp'`
条件：需要看到 MAC 层地址、排查 ARP/ICMP 时使用。
作用：`-e` 打印链路层头（源/目的 MAC、EtherType），`-nn` 保持数字地址与端口不解析。
`sudo tcpdump -i <IFACE> -Z <USER> -w <OUT.pcap>`
条件：以 root 启动抓包、但希望降权后再写输出文件时使用。
作用：`-Z` 在打开抓包设备之后、打开输出文件之前把 UID 切到指定用户、GID 切到该用户主组；输出路径必须对该用户可写。
`sudo tcpdump -i <IFACE> -s 0 -U -w - | wireshark -i -`
条件：需要边抓边在 Wireshark 里实时查看时使用。
作用：`-s 0` 不截断、`-U` 逐包刷新缓冲、`-w -` 把 pcap 写到 stdout，管道直接喂给 `wireshark -i -`。
`sudo tcpdump -i <IFACE> -nn -XX -c 1 'tcp port <PORT>'`
条件：需要连链路层头一起看十六进制、或对比 `-X` 与 `-XX` 差异时使用。
作用：`-XX` 在 `-X` 的基础上把链路层头也按十六进制加 ASCII 打印，`-c 1` 只看一个包。

## 参数核对与勘误（R-KALI-134）

- `-X` 打印每包数据（减去链路层头）的十六进制与 ASCII；`-XX` 连链路层头一起打印；`-A` 只打 ASCII，且与 `-x`/`-X` 互斥（用了 `-X` 时 `-A` 无效）。
- `-l` 是行缓冲（适合 `tee`、`tail -f`），`-U` 是逐包缓冲（适合写文件/管道给解析器）；man 明确 `-w` 写文件或管道时输出默认有缓冲，不配 `-U` 时下游可能长时间收不到包。
- `-e` 打印链路层头，适合看 MAC；`-i any` 是伪接口，链路层信息与具体网卡不同，抓 MAC 时用真实接口。
- `-Z user` 仅在以 root 运行时生效：打开抓包设备/输入文件之后、打开输出文件之前切换 UID/GID；因此 `-w` 的目录与文件必须对 `user` 可写，否则会在创建文件时失败。手册注明 `-Z` 默认启用（默认降权用户见发行版编译配置）。
- `-s 0` 表示不限制 snaplen（默认 262144 字节）；截断的包会显示 `[|proto]`，看完整载荷前先确认 snaplen。
- 权限：抓包要 `CAP_NET_RAW`；只读 pcap 不需要特权。`-Z` 不能替代启动时的 root/CAP_NET_RAW。

## 补写失败分支与检测观测（R-KALI-134）

- `-w -` 管道给 Wireshark 但没加 `-U`：界面长时间空白或只在大缓冲填满后跳一批包；加 `-U`，并在 Wireshark 里确认捕获接口是管道。
- `-Z` 指定的用户不存在或无权限写目标目录：打开输出文件阶段失败；换可写路径或改用对该用户可写的目录。
- `-e` 与 `-i any` 同用：拿到的是 cooked 头而非真实以太网头，MAC 解析不符合预期；换成具体网卡。
- `-X` 输出里出现 `[|tcp]`：snaplen 截断，补 `-s 0` 重新抓。
- 检测观测：抓包进程创建 `AF_PACKET` socket，审计/eBPF 可见带 `CAP_NET_RAW` 的进程；管道模式会同时出现 `tcpdump` 与 `wireshark` 两个进程，父进程是 shell 管道。`-Z` 只改变进程 UID，不改变抓包 socket 的权限来源，排查权限时看启动用户与 capability。

## 来源与许可

- 命令来自 tcpdump 4.99.x 实测与 `man tcpdump`；libpcap/tcpdump 为 BSD 许可；卡片为项目补写，MIT 许可。
- 机制参考 [tcpdump与过滤表达式](../tcpdump与过滤表达式/README.md)。
- 补写来源（R-KALI-134）：Kali `tcpdump` `4.99.7-2`（`pool/main/t/tcpdump/tcpdump_4.99.7-2_amd64.deb`，SHA-256 `6c60aee798a4ab9fe1bd627f27bf5d9e3d7f8d757f92879f14ff186ad18af217`；核对包内 `tcpdump.8` 的 `-X`/`-XX`/`-l`/`-e`/`-Z`/`-s`/`-U`/`-w -` 条目）；取得 2026-12-30 UTC；仅静态核对，未运行 tcpdump、未抓包；tcpdump/libpcap 为 BSD 许可，项目补写部分采用 MIT。
