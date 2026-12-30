# 抓包过滤表达式（R-PROTO-02）

- 服务：tcpdump/libpcap 抓包过滤（BPF） ｜ 端口：—（过滤表达式使用 `<PORT>`、`<PORT_HI>`） ｜ 动作：用 BPF 表达式按主机、网段、端口、TCP 标志位与载荷筛选流量；从过滤器文件读取表达式并离线编译输出 BPF 指令 ｜ 工具：`tcpdump`、`libpcap`、`chmod`（补写限制过滤器文件权限） ｜ 适用系统与版本：Linux；tcpdump 4.99.x（原卡实测；补写核对 Kali 源包 `tcpdump` `4.99.7-2` 与 libpcap `1.11.1` 源码），libpcap 1.11.x ｜ 前提：可读的 pcap 或可抓包的接口（抓包保存需相应抓包权限；`-d` 离线编译不需抓包权限）；`-r` 时作用于读取流；`<FILTER_FILE>` 为本地过滤表达式文本文件 ｜ 占位符：`<PCAP>`、`<TARGET_IP>`、`<PORT>`、`<PORT_HI>`、`<IFACE>`、`<FILTER_FILE>`、`<OUT>` ｜ 证据状态：文档核对（R-KALI-628 补写；原 R-PROTO-02 段落保留原靶场实测）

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

## 预期输出与失败分支

- `syntax error` → 检查 `not`/`and`/`or` 优先级和括号；`tcp[tcpflags]` 必须是字节下标写法，写 `tcp.flags` 不认。
- 引号被 shell 展开 → 单引号包住整个表达式，不要在双引号里写 `$`。
- `-A` 看不到 HTTP 正文 → 抓包时用了 `-s` 截断，或包在 TLS 里；后者无法用 BPF 匹配明文，只能看 TLS 元数据（见 [tshark读取.md](tshark读取.md)）。
- 与 Wireshark 显示过滤器语法完全不同，不要把 `http.request.method == "GET"` 写在 tcpdump 里（见 [显示过滤器.md](显示过滤器.md)）。

## 对应检测观测

- 常见告警规则以协议字段为条件（如 Suricata 的 `http.uri`/`dns.query`），抓包阶段可先用 BPF 粗筛再交给 IDS 精匹配；见 [Suricata运行.md](Suricata运行.md)。
- 若现场只能抓到 SYN 没有 SYN-ACK，可结合防火墙日志判断是否被中间设备丢弃。

## 过滤器文件与 BPF 汇编输出补写（R-KALI-628）

`sudo tcpdump -i <IFACE> -F <FILTER_FILE> -w <OUT>`
条件：需要把较长或含多层括号的 BPF 表达式写在文件 `<FILTER_FILE>` 中、在指定网卡 `<IFACE>` 上抓包并把匹配包保存到 `<OUT>` 时使用；`-F` 让命令行参数里只出现文件路径而不是过滤串正文（减少 shell 多层引号/转义破坏，也避免过滤里的内部地址端口直接暴露在 `ps` 参数列表与 `execve` 审计命令行中）。
作用：源码参数循环里 `case 'F'` 只是把路径存进 `infile`，随后统一走 `if (infile) cmdbuf = read_infile(infile); else cmdbuf = copy_argv(&argv[optind]);`（`tcpdump.c` 2544–2547 行）——**给了 `-F` 就只编译文件里的过滤表达式，命令行后面再写的过滤表达式会被忽略**（手册 `\-F` 原文 `An additional expression given on the command line is ignored.`，不是拼接也不是报错），若写多个 `-F` 参数则后一个路径覆盖前一个。`read_infile`（源码 1117–1158 行）按文件大小一次性读入内存，并**把 `#` 到换行符之间的注释字符替换成空格**（注释 `/* replace "# comment" with spaces */`）后以 NUL 结尾交给一次 `pcap_compile`：所以 `<FILTER_FILE>` **支持 `#` 注释和空行**，但换行对 BPF 语法只是空白分隔——**整个文件是一个完整过滤表达式而不是一行一条独立规则**，跨行条件之间必须写 `and` 或 `or`（例如换行写两行 `tcp port <PORT>` 而中间不写 `or` 会直接编译语法错误）。正常不带 `-d` 时 `-w` 用 libpcap 写 pcap 文件且默认不往终端打印包详情，抓包需要 root 或相应 `CAP_NET_RAW` 权限。
`chmod 400 <FILTER_FILE>`
条件：`<FILTER_FILE>` 含敏感内网拓扑过滤特征，希望限制为**仅属主可读**（属主可读、组和其余用户完全不可读不可写）时使用；这是纯本地文件权限设置，不接触网络。
作用：`chmod 400` 设八进制权限位为属主只读（r--）、其余全 0（---）；若日常还要编辑可改 `600` 保持组/他人不可访问，任务要求“仅属主可读”时 `400` 最贴合。结合 Kali 打包降权规则核对读取时机：`tcpdump.c` 中 `read_infile`（2545 行）与 `pcap_compile`（2552 行）都在降权函数 `droproot`（约 2652 行）**之前**执行，因此 `<FILTER_FILE>` 属主设为 root 且 `chmod 400` 时，用 `sudo tcpdump -i <IFACE> -F <FILTER_FILE> -w <OUT>` 启动仍能由 root 正常读出文件。反之如果不用 `sudo` 而以普通用户身份直接运行 `tcpdump`，`<FILTER_FILE>` 的属主必须设为该普通用户本人——属主是 root 时 `400` 会让普通用户进程报 `can't open ...: Permission denied` 退出码 1。另外 Kali `4.99.7-2` 默认按 `-Z tcpdump` 降权（Debian 补丁 `0003-Drop-root-privileges-before-opening-first-savefile-`），不带 `-C`/`-G` 时以 root 创建首个 `-w` 文件再 `chown` 给 `tcpdump` 用户，带 `-C`/`-G` 时先降权再打开保存文件（输出目录需对 `tcpdump` 用户可写）——所以 `<OUT>` 的目录权限和文件属主归属也要一并留意。
`tcpdump -ddd 'tcp port <PORT>'`
条件：只想离线拿到过滤表达式的 BPF 十进制指令序列供程序解析核对、不抓包也不连接任何网卡时使用；不带 `-i` 的 `-ddd` 不需要 root。
作用：源码对 `d` 选项是累加计数（`case 'd': ++dflag`），`pcap_compile` 成功后执行 `if (dflag) { bpf_dump(&fcode, dflag); ... exit_tcpdump(S_SUCCESS); }`——**打印完指令立即以退出码 0 退出**，不抓包、不把过滤器下发到内核，也不创建或写入 `-w` 文件。未给 `-i` 也未给 `-r` 而带 `-d` 系参数时走 `else if (dflag && !device)` 分支：用 `pcap_open_dead` 建离线伪句柄而不打开真实接口，默认链路类型为 Ethernet（`DLT_EN10MB`）并向 stderr 打一行 `Warning: assuming Ethernet`（可用 `-y` 指定别的 DLT），未显式给 `-s` 时 snaplen 取 `MAXIMUM_SNAPLEN`（宏值 262144，即 256 KiB）。libpcap 的 `bpf_dump` 源码在 `option > 2` 时的输出格式固定为：**首行输出十进制指令总数 `n`（`printf("%d\n", n)`）**，随后 `n` 行每行四个以空格分隔的无符号十进制数（`printf("%u %u %u %u\n", code, jt, jf, k)`）——分别是 BPF 操作码合成值 `code`、条件为真时的相对跳转步数 `jt`、为假时的相对跳转步数 `jf`、操作数/偏移常量 `k`。stdout 上没有任何标题装饰行（提示在 stderr），所以可直接按纯文本数字流读取。
`tcpdump -ddd -F <FILTER_FILE>`
条件：在上线前离线检查 `<FILTER_FILE>` 的 BPF 编译是否成功并查看其十进制指令形态，同时不想把过滤串明文放在命令行参数里时使用；不需要网卡与 root。
作用：`-F` 与 `-ddd` 组合时照样只读文件编译后早退，不读包也不抓包，stdout 只有 `n` 加指令行的纯数字输出。注意 shell 重定向的时序陷阱：写 `tcpdump -ddd -F <FILTER_FILE> > <OUT>` 时，shell 会在启动 tcpdump **之前**先把 `<OUT>` 打开并截断为 0 字节——如果 `<FILTER_FILE>` 不存在、权限不够或过滤表达式有语法错误，tcpdump 以退出码 1 报错，留下的 `<OUT>` 是空文件，下游若不看退出码直接读空文件会误当成“0 条匹配指令”（实际上首行指令数本来就不该为 0）。批量脚本里建议先捕获 stdout 或写临时文件，确认 `rc = 0` 且解析出的首行整数等于后续行数后再落盘为 `<OUT>`。另外过滤文件里**不会进行 shell 变量展开**（例如写进 `$PORT` 只会作为非法字符触发语法错误），常量端口必须直接写数字。
`tcpdump -ddd -O -y RAW 'tcp port <PORT>'`
条件：需要关闭 BPF 优化器查看未经压缩合并的原始指令结构，或目标字节流是纯 IPv4/IPv6 起始（无以太网二层头，如某些 `RAW` 链路类型抓包）的过滤器编译时使用。
作用：`-O`（长选项 `--no-optimize`）把 `Oflag` 置 0 传给 `pcap_compile`（默认 `Oflag` 初值为 1 开启优化），关闭公共子表达式合并与跳转优化后 `-ddd` 首行的 `n` 往往会变大、跳转步数也随之改变——所以写程序按 `-ddd` 解析指令时不要把开启优化的固定指令条数/固定槽位号写死跨开关复用。`-y` 用 `pcap_datalink_name_to_val` 把名称转成 DLT（如 `EN10MB`、`RAW`、`LINUX_SLL` 等 libpcap 识别的 DLT 名；不认识的名称报 `invalid data link type` 退出码 1），在省略 `-i` 的 dump 分支里覆盖默认 `DLT_EN10MB`。链路类型不同，BPF 里取 IP 头起始位置的偏移就不同（以太网 `EN10MB` 含二层帧头偏移，而 `RAW` 从网络层包头起算），拿错 DLT 编译出的指令去过滤异链路类型的数据会造成偏移错位或完全漏匹配。若同时指定了 `-i <IFACE>`，则按源码进入 `open_interface` 分支打开真实接口以接口 DLT 编译（手册 `-d` 段说明 DLT 优先取 `-r` 输入文件、再取 `-i` 接口等规则），此时可能需要抓包权限，不再是纯离线伪句柄路径。
`tcpdump -r <PCAP> -F <FILTER_FILE> -ddd`
条件：手头已有离线抓包文件 `<PCAP>`（尤其链路类型不是以太网 `EN10MB` 时），希望严格按该文件的链路类型编译 `<FILTER_FILE>` 并核对十进制 BPF 指令、同时不解析输出包内容时使用。
作用：指定 `-r` 时 `pd` 由 `pcap_open_offline` 打开，编译上下文里的 DLT 来自 `pcap_datalink(pd)`（stderr 会打印 `reading from file ...`、link-type 与 snapshot length 一行说明文字），随后仍然命中 `if (dflag)` 早退分支：打印 `bpf_dump` 后立即返回 0，**不会进入包读取循环**。因此 `tcpdump -r <PCAP> -ddd ...` 不是用来回放统计匹配包数的命令（它连一个包都不会过滤输出），它的作用只是借 `<PCAP>` 的链路层类型做离线编译验证；要看过滤文件对 `<PCAP>` 的过滤效果请去掉 `-ddd` 改用正常 `tcpdump -nn -r <PCAP> -F <FILTER_FILE>` 形式执行。还要区分“语法可编译”和“语义正确”：只要 libpcap 语法接受，`-ddd` 都返回 0（例如把 `and` 误写成 `or` 一样退出 0 并输出合法指令），过滤业务效果必须在离线回放或授权靶场实测验证。

## 过滤器文件与汇编输出判读边界（R-KALI-628）

- **退出码与重定向文件安全**：`tcpdump` 的退出码枚举见 `status-exit-codes.h`：`S_SUCCESS` 为 0，`S_ERR_HOST_PROGRAM` 为 1（文件打不开、读文件失败、`-F` 语法编译报错、非法 DLT 名等 `error()` 路径统一退出码 1 并把错误文本写 stderr），另有 `S_ERR_ND_*` 12–15 属于包解析/写文件阶段的内部状态码（普通离线编译早退不会走到）。所有提示与警告（含 `Warning: assuming Ethernet`、`reading from file ...`）都写 **stderr**，BPF 指令只在 **stdout**，所以 `-ddd` 配 `2>错误日志` 得到的 stdout 是干净的指令文本；只要带 `-i` 实时抓包或加 `-w` 写文件才需要抓包/写目录权限，纯 `-d`/`-ddd` 无 `-i` 无 `-r` 不需要 root。
- **`-ddd` 输出行数与字段核对**：输出总行数恰好是首行数字 `n` 加 1；解析程序先读第一行转整数作为指令条数，再逐行读满 `n` 行四列十进制整数，不要直接对全文按“第 N 行是第 N 条指令”硬编码而漏掉首行计数。四列分别是 `code`、`jt`、`jf`、`k`，均按无符号 `%u` 打印；`code` 是操作码与寻址/比较模式合成的整数编码而不是 ASCII 助记符，具体指令助记对应关系随 BPF 规范固定而指令条数与常量 `k` 随表达式、DLT、`-O` 优化开关和 libpcap 版本变化。跨 libpcap 版本复现固定指令流时请同时记录版本（本补写核对 Kali libpcap `1.11.1` 的 `bpf_dump.c` 与 tcpdump `4.99.7` 的 `tcpdump.c`）。
- **`-F` 文件解析边界**：`read_infile` 依赖 `fstat` 的文件大小一次性 `read`（拒绝大于 `INT_MAX` 的文件），它按常规普通文件字节读入，**不要用命名管道（FIFO）喂 `-F`**——FIFO 的 `st_size` 为 0 会导致读不到内容。`#` 注释规则是从任意位置的 `#` 起到该行换行符为止全替换为空格（所以表达式里不要把 `#` 当其他用途符号），引号包裹字符串与 libpcap 常规语法一致即可；文件编码用纯 ASCII/UTF-8 文本，避免 BOM 或不可见控制字符混在过滤串里引起 libpcap 语法报错。
- **命令行与文件泄露面对照**：把长表达式从命令行挪进 `-F` 文件只是隐藏了“参数列表”这一层（`ps`、`/proc/进程号/cmdline`、auditd `execve` 参数里看不到过滤内容），但文件本身的路径、属主权限、磁盘备份以及进程运行时的打开文件列表仍可能暴露位置；过滤规则内若包含敏感内网地址段仍应按内部敏感配置管理。同理 BPF 指令文本本身也可能泄露内部端口与网段常量（`port`/`host` 常量编码在 `k` 列里），`-ddd` 导出的文件同样按需限制读取权限。
- **与显示过滤器和其他工具的边界**：`-F` 文件里的语法仍然是 libpcap 抓包过滤语法（BPF 语法，与原卡强调一致），**不能**写 Wireshark 显示过滤器语法（如字段名带点 `ip.src == ...` 或 `http.request.method`）；相反把抓包过滤表达式拿到 Wireshark/tshark 的显示过滤框 `-Y` 里也不通用。`-d` 系列输出的是给内核/离线匹配器执行的经典 BPF 指令而非给人直接判断过滤命中率的工具——排查“过滤结果不符预期”优先回到 `-r <PCAP>` 离线回放看匹配包数与内容。

## 来源与许可

- 语法来自 `pcap-filter(7)` man 页与 tcpdump 4.99.x 实测；BPF 编译器为 libpcap（BSD 许可）；卡片为项目补写，MIT 许可。
- R-KALI-628 补写来源（取得 2026-12-30，静态核对未抓包）：Kali 源包 `tcpdump` `4.99.7-2`（<https://http.kali.org/kali/pool/main/t/tcpdump/>，`tcpdump_4.99.7.orig.tar.xz` SHA-256 `39675dfa06fb0e99be8da5d4a1784acbaab58ae0870231d956ff7870cb99eec1` 与 `tcpdump_4.99.7-2.debian.tar.xz` SHA-256 `b523532db7b6dcb8caa9aede8b55759a1c5c74fc96036d36c7aff6c7850a871d` 均重算与 `.dsc` 一致）中的 `tcpdump.c`（`getopt` 中 `F`/`d`/`y`/`O` 分支、`read_infile` 1117–1158 行、DLT 选择与 `pcap_open_dead` 2378–2401 行、`cmdbuf` 选择/`pcap_compile`/`bpf_dump` 早退 2544–2560 行、`error`/`exit_tcpdump`、`droproot` 调用位置）、`tcpdump.1.in`（`-F`、`-d`、`-dd`、`-ddd`、`-O` 说明）、`status-exit-codes.h`、`netdissect.h`（`MAXIMUM_SNAPLEN` 262144）与 `debian/patches/0003-Drop-root-privileges-before-opening-first-savefile-.patch`、`drop-privs-silently.diff`；Kali `libpcap` `1.11.1-1`（<https://http.kali.org/kali/pool/main/libp/libpcap/>，`libpcap_1.11.1.orig.tar.xz` SHA-256 `ac3b1ee6c6b3a52f77d530b4b54d08f8adcb9929c2c47ac5bfd3db70e73df6da` 与 `libpcap_1.11.1-1.dsc` 一致）中的 `bpf_dump.c`（`option` 1/2/>2 三种输出格式源码）。tcpdump 与 libpcap 均为 BSD 许可；补写文字 MIT。- 语法来自 `pcap-filter(7)` man 页与 tcpdump 4.99.x 实测；BPF 编译器为 libpcap（BSD 许可）；卡片为项目补写，MIT 许可。
