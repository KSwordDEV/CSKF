# SNMP 与时间（R-REC-08）

- 服务：SNMP（v1/v2c/v3）与 NTP 时间源 ｜ 端口：161/udp（补写支持 `-p`/`:` 指定自定义端口 `<PORT>`）、123/udp ｜ 动作：查询 system 子树、批量猜测 community、用 `braa` 异步只读 GET/WALK 核对多个 OID、核对时间偏差 ｜ 工具：`snmpwalk`、`snmpget`、`onesixtyone`、`braa`（补写）、`ntpdate`、`chronyc` ｜ 适用系统与版本：net-snmp 5.9.x；onesixtyone（原 R-REC-08 Kali Rolling 实测，补写核对 Kali 源包 `0.3.4-1`，程序内横幅硬编码 `0.3.3`）；braa 补写核对 Kali 源包 `0.90.1-1`；ntpdate/chronyc 仅文档核对 ｜ 前提：161/UDP（或 `<PORT>`）可达且 community 正确（v1/v2c）；仅在书面授权范围内使用，`braa` 只用 GET/WALK 只读语法不碰 `=` SET 写操作；`<IP_LIST>` 只放纯 IPv4/CIDR 数字地址 ｜ 占位符：`<TARGET_IP>`、`<COMMUNITY>`、`<COMMUNITIES>`、`<IP_LIST>`、`<OUT>`、`<PORT>` ｜ 证据状态：文档核对（R-KALI-151 补写；原 R-REC-08 段落保留原靶场实测与原文档核对标注）

## 查询系统 OID 子树

`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：需要遍历 MIB-II system 组（`1.3.6.1.2.1.1.*`）时使用。
作用：`-v2c` 用 v2c、`-c` 指定 community，`<TARGET_IP>:161` 可写端口，末尾数字 OID 不依赖 MIB 文件。
`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 system`
条件：本机已加载 MIB、希望用可读名 `system` 查询时使用。
作用：语义同数字 OID；未配置 MIB 目录时报 `Unknown Object Identifier`，不是服务端错误。
`snmpget -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.5.0`
条件：只需要读单个标量（如 sysName）时使用。
作用：末尾 `.0` 是实例号，只返回该实例的值而不用遍历整棵子树。
`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.2.2.1.2`
条件：需要列出接口名（ifDescr 列）时使用。
作用：遍历 `.2.2.1.2` 列，返回每个接口索引对应的名称。

判读：system 组常见字段：`sysDescr`（设备/Agent 描述）、`sysObjectID`（厂商企业号，如 `iso.3.6.1.4.1.8072.3.2.10` 中 8072 为 net-snmp）、`sysUpTime`（`Timeticks`，单位 0.01 秒）、`sysContact`、`sysName`、`sysLocation`、`sysServices`。接口名示例：`.2.2.1.2.1 = "lo"`，其后索引依次为各网卡的描述串。`snmpwalk ... system` 报 `system: Unknown Object Identifier (Sub-id not found: (top) -> system)` 说明本机未安装/未配置 MIB（或需 `-m` 指定），用数字 OID 绕开；想用名字则安装 `snmp-mibs-downloader` 并设置 `-m ALL`。

## 社区名猜测与错误社区

`onesixtyone -c <COMMUNITIES> <TARGET_IP>`
条件：需要用字典并发探测 v2c community 时使用。
作用：`-c` 指定字典（每行一个社区名），命中后一行直接带出 sysDescr。
`snmpwalk -v2c -c wrong <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：用错误 community 观察预期失败回显时使用。
作用：请求会在超时后返回 `Timeout: No Response from <TARGET_IP>:161`。

判读：`onesixtyone` 命中时每行先给出 `<TARGET_IP>`，方括号内为命中的 `<COMMUNITY>`，其后直接带出该 Agent 的 sysDescr 文本。错误 community 的 `snmpwalk` 先挂起到超时再打印 `Timeout: No Response`，注意退出码仍是 `rc=0`，不要用退出码判断是否成功，要看输出。探测不到响应也可能是防火墙或 ACL 限制（`rocommunity` 只允许特定来源），不一定是 community 错误。

## 时间信息

靶场仅有 sysUpTime 与系统时间、未运行 NTP 服务时，只能用 sysUpTime 粗估在线时长：`Timeticks / 100 / 86400` 天。若要查时钟偏差（Kerberos 等依赖时间差小于 5 分钟），用普通客户端查询 NTP（123/UDP）；以下两条为文档核对，未在靶场运行：

`ntpdate -q <TARGET_IP>`
条件：需要查询目标 NTP 的偏差且不改变本机时间时使用（仅文档核对）。
作用：`-q` 只查询不设置时间，输出 offset/delay 与 Stratum。
`chronyc -n tracking`
条件：本机以 chrony 同步、需查看当前同步源与系统时钟偏移时使用（仅文档核对）。
作用：`-n` 不解析主机名，输出参考源、Stratum 与偏移量。

## 预期输出与失败分支

- `Timeout: No Response`：先确认 `-v2c` 与 community；再试 `-v3` 或检查 UDP 161/出方向 ACL。
- `Unknown Object Identifier`：MIB 未加载，换数字 OID。
- community 命中：查 `1.3.6.1.2.1.2.2`（接口）、`1.3.6.1.2.1.4.20`（ARP）、`1.3.6.1.2.1.25`（主机资源，若支持），逐项读并保存。
- 无任何 community 命中：记录为「161 未开放或受 ACL 限制」，换赛道。

## 对应检测观测

- UDP 161 上来自单一来源的连续不同 community 请求（onesixtyone 的固定请求模式，默认 10ms 间隔）。
- SNMP walk 产生的连续 GETBULK/GETNEXT 序列，覆盖整棵 system/interfaces 子树。
- `rocommunity` 只绑定特定管理网时，越界来源会因无响应而不可见——这是盲区，需要边界防火墙记录。

## onesixtyone 列表输入与 braa 只读批量补写（R-KALI-151）

`onesixtyone -c <COMMUNITIES> -i <IP_LIST> -o <OUT>`
条件：有一组授权范围内 IPv4 主机清单文件 `<IP_LIST>` 与候选 community 字典 `<COMMUNITIES>`（空白字符分隔），希望批量探测并把结果写入日志文件 `<OUT>` 时使用；用 `-i` 后命令行不再读取位置主机参数，只传 `<IP_LIST>` 不必再重复给 `<TARGET_IP>`。
作用：候选写法与源码参数表一致：`getopt` 串为 `"c:di:o:p:s:w:q"`。`-c` 读 community 字典时 C 代码按任意空白字符（空格、换行、制表符）切词而非严格逐行，单条最长只保留 31 字符（宏 `MAX_COMMUNITY_SIZE` 为 32 含结尾 NUL，超出字符静默丢弃），最多读取 16384 条（`MAX_COMMUNITIES`），超出条目跳过且只在 debug 模式打印提示；若不给 `-c`，程序默认只试 `public` 和 `private` 两个内置 community（不是空字典）。`-i` 指定的文件支持以 `-` 为文件名（`-i -`）从标准输入读主机列表；文件内主机以换行/空格/制表符分隔并忽略 `\r`（兼容 CRLF，但逗号分隔无效）。每个地址经 `add_host` 用 `AI_NUMERICHOST` 解析，只接受纯数字 IPv4 或 IPv4/CIDR（如 `10.0.0.0/24`，掩码 1–32），不解析 DNS 主机名，非法地址报 `Malformed IP address` 退出码 1；CIDR 展开包含网络地址与广播地址（`/24` 会发满 256 个地址），主机数组上限 `MAX_HOSTS` 为 65536，超出上限同样返回 -1 并以 `Malformed IP address` 报错退出 1。`-o` 用 `"w"` 模式打开 `<OUT>`，同名旧文件直接清空覆盖不询问，成功打开会先向 stdout 打印 `Logging to file ...`。
`onesixtyone -s -q -c <COMMUNITIES> -i <IP_LIST> -o <OUT>`
条件：只想拿到命中主机的 IP 列表用于后续单台核对，同时把结果落盘且不希望 stdout 被详细描述串刷屏时使用；`-q` 在这里与 `-s`、`-o` 一起配合。
作用：源码里 `-s`（`o.print_ip = 1`）的实际行为与帮助里 `short mode, only print IP addresses` 不完全一致：正常收包路径先用 `logr` 打印完整的“IP 空格 [community] 空格 sysDescr”行，随后 `if (o.print_ip)` 分支临时把 `o.quiet` 置为 0 再调 `logr` **额外打印一行纯 IP**——所以只写 `-s` 不加 `-q` 时每个响应会输出两行（一行完整结果加一行纯 IP），并不是只打印 IP。加上 `-q` 后前面的详细 `logr` 被抑制，而纯 IP 行因临时解除 `quiet` 仍会输出到 stdout 并写入 `-o` 指定的 `<OUT>`，这才得到干净的纯 IP 列表（同时 `-s` 为真使程序跳过“quiet 无日志将丢失结果”的警告分支）。对比只用 `-q` 不加 `-s` 但配 `-o <OUT>` 的情况：stdout 安静但 `<OUT>` 里写入完整 `IP [community] sysDescr` 结果；若只写 `-q` 而不加 `-o` 也不加 `-s`，程序打印警告 `Warning: quiet mode specified without logging, you will lose your scan results` 后照常发包，但既不存盘也不在终端显示命中详情（纯丢结果，别这么写）。
`onesixtyone -w 50 -p <PORT> -c <COMMUNITIES> <TARGET_IP>`
条件：在授权仿真靶场把 SNMP Agent 映射到非标准 UDP 端口 `<PORT>`，或希望把默认 10 ms 的包间间隔放宽到 50 ms 降低瞬时 UDP 发包速率时使用；目标位置给单个 IPv4 或 CIDR。
作用：帮助里 `-p` 后面没有印参数占位符，但 `getopt` 串中 `p:` 带冒号说明 **`-p` 必须跟一个参数**：漏给端口参数会进入 `case '?'` 打印帮助并 `exit(1)`。源码对 `-p` 值的校验仅为 `strtol(optarg, NULL, 10) == 0`：写非数字字符串（strtol 得 0）报 `Malformed port: ...` 退出码 1，而负数或大于 65535 的整数不做范围检查直接交给 `htons` 截断，实际使用请只给 1–65535 的合法 UDP 端口号。`-w n` 的单位是毫秒（帮助原文 `default 10`），源码 `main` 在每次 `sendto` 后立刻调用 `receive_snmp(sock, o.wait, ...)`——所以 `-w` 既是发送间隔也是每发一个包后的收包监听窗口，并非“先一口气全部发完再统一等 `-w`”。全部目标循环结束后 `main` 还会硬编码调用一次 `receive_snmp(sock, 5000, ...)` 额外等待 5 秒收迟到响应（这段固定 5 秒不受 `-w` 影响），因此短任务即使把 `-w` 调小也至少会在收尾阶段多花 5 秒。
`braa -2 -t 3 -r 2 <COMMUNITY>@<TARGET_IP>:<PORT>:.1.3.6.1.2.1.1.1.0`
条件：在授权实验台中已知候选 community 字符串 `<COMMUNITY>`，想按 SNMPv2c 精确读取目标 `sysDescr.0`（1.3.6.1.2.1.1.1.0）核对是否命中时使用；`<COMMUNITY>` 在这里是直接写的一个字符串而非字典文件名。
作用：清单候选 `braa <COMMUNITY>@<TARGET_IP>:161:1.3.6.1.2.1.1` 有两处关键问题：① `braa` 自写 ASN.1 栈没有 OID 名字解析，且 `braa_OID_CreateFromString`（`braaoids.c` 46–88 行）的 `while(*str)` 只处理 `.` 后接十进制数字段，遇到非 `.` 开头字符直接返回 NULL——**OID 必须带前导点**（例如 `.1.3.6.1.2.1.1.1.0`），候选不带前导点的 `1.3.6.1.2.1.1` 会报 `Unable to process queries: Invalid OID ...` 并退出码 1；② `queries.c` 中不以 `*` 结尾也不含 `=` 的项会被当成普通 GET（`type = 0`），对非叶子节点 `.1.3.6.1.2.1.1` 发单值 GET 通常只换回 `noSuchName` 错误而不是遍历子树（遍历子树必须写成 `.*` 结尾，见下一单元）。本单元写带实例号 `.0` 的叶子 OID `.1.3.6.1.2.1.1.1.0` 并加 `-2` 走 SNMPv2c：源码 `main` 的 `ver` 初值是 `BRAA_VERSION_SNMP1`——**braa 默认同样发 SNMPv1**，不加 `-2` 对只放行 v2c 的社区配置会无响应。查询串通用格式为 `[community@]hostrange[:port]:oid`（community 省略时默认 `public`、端口省略时默认 `161`）。`-t 3` 设每轮等待响应秒数（默认 2 秒），`-r 2` 设重试次数（默认 3；`-r 0` 触发 `Invalid retry count.` 退出码 1，最小写 1）。
`braa -2 -t 3 -d 10000 <COMMUNITY>@<TARGET_IP>:<PORT>:.1.3.6.1.2.1.1.*`
条件：需要在授权隔离实验台对已知 community 遍历 `system` 子树（只读 WALK 而非单点 GET）并显式拉开发包间隔时使用；OID 以 `.*` 结尾表示从该子树根开始 WALK。
作用：查询串以 `*` 结尾且前一字符为 `.` 时进入 `type = 2` WALK 分支（源码把结尾的 `.*` 截掉后解析剩余数字 OID），默认 WALK 用 SNMP GetNext 请求逐轮推进（`braa_GetNextRequestMsg_Create`）。若要改用 GETBULK 加速可另加 `-b` 参数（后跟十进制 max-repetitions 整数），但源码创建 GetBulk 报文时仍直接传 `qh->version` 不自动升协议版本（`queries.c` 450 行），所以 **`-b` 必须与 `-2` 一起用**，避免给 v1 代理发带 v1 版本号的 GetBulk 报文。`-d` 的单位是微秒且**默认值为 0**（源码 `sdelay = 0`）——不加 `-d` 时 braa 在单组内以接近 CPU 极限的速度连发 UDP 包，本例给 `-d 10000`（10 ms）主动限速，授权网段或仿真环境首次运行建议先小范围低速试跑。同一查询串冒号后可写多个以英文逗号分隔的子查询（例如 `.1.3.6.1.2.1.1.1.0,.1.3.6.1.2.1.1.5.0`），子查询后可加 `/标签`（`index(q, '/')` 取斜杠后部分作标签，故标签本身不要再含 `/`）方便在输出里辨认字段；`hostrange` 支持形如 `10.0.0.1-10.0.0.254` 的首尾两个完整点分 IPv4 范围（右端也用 `inet_aton` 解析，不能省略前三段只写 `-254`，否则 `0.0.0.254` 小于起始地址报 `Invalid range`），且**不支持 CIDR 斜杠**（写 `10.0.0.0/24` 会在 `inet_aton` 处报 `Invalid IP address`——这一点与 `onesixtyone` 相反）。
`braa -2 -w 20000 -p 300 -t 3 <COMMUNITY>@<TARGET_IP>:161:.1.3.6.1.2.1.1.1.0 <COMMUNITY>@<TARGET_IP>:161:.1.3.6.1.2.1.1.5.0`
条件：需要对同一目标在一次运行中传入多条独立的只读查询串（如同时读 `sysDescr.0` 与 `sysName.0`）并控制批次间隔时使用；多个位置参数各自是一条完整的 `community@ip:port:oid` 查询串。
作用：`braa` 在 `getopt` 解析完选项后从 `optind` 起把剩余所有位置参数逐个传给 `bapp_rangesplit_query`（也可用 `-f` 从文件按行读入），同一 community 与端口的多个普通 GET 会被合并进同一个 `GetRequest` 消息结构（`getmsg` 复用并 `Insert` OID）再按主机范围发送——注意单包上限 1500 字节：`braa.1` 的 BUGS 段明确说明 `braa` 单个包永不超过 1500 字节，一组里塞入过多/过长 OID 达到上限时会导致整个扫描过程终止，文档建议单组规模保守（原文提到 15 个左右已显危险）。三组延时参数单位完全不同不要混写：`-d` 是每包之间微秒（默认 0）；`-w` 是每组查询包之后微秒（`DEFAULT_XDELAY` 默认 20000 即 20 ms）；`-p` 是相邻轮次（pass，含重试轮）之间毫秒（默认 500 ms，本例改 300 ms）。本命令不加 `-v` 时正常跑完只逐条打印查询结果，若加 `-v` 结束时额外打印一行汇总：`... queries made, ... queries acknowledged`（可用来判断发出了请求但设备未确认的比例）。

## onesixtyone 与 braa 补写失败分支与边界（R-KALI-151）

- **onesixtyone 协议版本与退出码真相**：`build_snmp_req` 构造的报文版本字节为 `0x00`（BER INTEGER 0 对应 SNMPv1，注释也写 `// Version: 1`），PDU 类型 `0xa0`（GetRequest），OID 固定硬编码 `1.3.6.1.2.1.1.1.0`（只查 `sysDescr.0`）；其响应解析函数 `parse_snmp_version` 同样只接受版本整数 0（SNMPv1），并要求 PDU 为 `0xa2`（GetResponse）且 `error-status` 为 0（非 0 打印 `Host responded with error ...` 后返回）。所以目标 Agent 若只启用 SNMPv2c/v3 或 ACL 拒绝 v1，onesixtyone 会完全收不到合法命中——此时不能反推 community 一定错。**无论扫中多少 community，正常跑完 `main` 末尾恒 `return 0`**（0 个 community 字典或空 `<COMMUNITIES>` 文件解析为 0 条时也同样跑完返回 0），脚本判成功只能匹配输出里的 community 命中行而非看退出码。错误退出码 1 的情况包括：未知选项/缺选项参数、无 `-i` 时漏给位置主机、`-c` 与位置 community 字符串同时给（源码显式判 `usage(); exit(1)`——不给 `-c` 时位置第 2 个参数只是**单个 community 字符串**，不能写第二个字典文件路径）、多余位置参数、文件打开失败、IP/端口校验失败、`-w` 以外非法参数等。
- **onesixtyone 输出碎片与耗时估算**：所有接收都在一个 UDP socket 上进行，源码在确认报文合法性之前就先调用 `logr` 打出了来源 IP 前缀；若网内恰好收到无关/畸形 UDP 数据报导致后续 ASN.1 解析中途返回，终端或日志里可能留下半行残缺文本（判断有效命中以完整形如 `IP [community] sysDescr` 行为准）。耗时估算按“community 数 × 主机数 × `-w` 毫秒 + 固定收尾 5000 ms”粗算，把 `-w` 从 10 调到 100 毫秒在大字典下总时长会放大十倍。工具二进制版本横幅在 `usage()` 里硬编码为 `onesixtyone 0.3.3`（源码注释也是 0.3.3），即使安装的是 Debian/Kali `0.3.4-1` 包属正常现象，不是装错包；许可以 `GPL-2+` 为准。
- **braa 只读红线：绝不混用 SET**：`braa` 查询串第三个分支 `oid=value` 对应 **SNMP SET 写请求**（`type = 1` 调 `braa_SetRequestMsg_Create`，值支持 `i` INTEGER、`a` IPADDRESS、`s` OCTET STRING、`o` OID 类型前缀，不带前缀时自动识别类型），示例文档里也有用 RW community 写 `sysLocation` 的演示。本卡只收录只读 GET 与 WALK，严禁在任何未明确授权写入的系统上用 `private` 或其他 RW community 执行 `braa` 的 `=` 查询（SNMPv1/v2c community 在明文 UDP 上可被嗅探，测试字典同样只在隔离授权网段使用）。
- **braa 输入文件与退出码细节**：既无 `-f` 有效查询也无位置查询参数时，程序打印帮助并返回退出码 **1**（`-h` 主动看帮助则返回 0）；`-r 0` 报 `Invalid retry count.`、`-a` 总超时参数写 0 报 `Invalid alarm time.` 均退出 1。`-f` 查询文件参数按每行一条查询串读取（后跟文件路径），源码用 `fgets` 读取后只剥离 `\n` 不剥离 `\r`——**CRLF 行尾会让 OID 解析遇到 `\r` 失败报 `Invalid OID` 退出 1**，先转 Unix LF；长度不超过 2 字符的行直接跳过。`-a` 后跟秒数参数的全局硬超时通过 `signal(SIGALRM, doquit)` 调 `_exit(0)` 立即结束进程——**触发 `-a` 超时强杀时退出码也是 0**，需要确认任务完整结束时用 `-v` 核对 `queries made` 与 `queries acknowledged` 并检查是否提前中断，不能只看退出码。`braa` 只支持数字 IPv4（不支持 IPv6 与 FQDN，也不需要 MIB 文件；名字转数字可用 net-snmp 的 `snmptranslate -On system.sysName.0` 离线转换后再写进查询串）。
- **自带精简协议栈与检测观测**：`braa` 自带 SNMP/ASN.1 栈（不依赖 net-snmp 动态库，官方 man 自述实现“not standard-conforming”），支持 ASN.1 类型限于 integer/gauge/counter/timeticks、counter64、string、ipaddress、OID，遇到特殊厂商自定义类型时输出可能不完整。检测视角补充原卡：onesixtyone 与 braa **默认都发 SNMPv1**；onesixtyone 的请求顺序是**外层循环 community、内层循环主机 IP**（同一个 community 先扫遍整个主机清单再换下一个 community），且固定只查 `sysDescr.0`、固定 4 字节 request-id 编码；braa 默认 `-d 0` 微秒间隔全速连发在 161/udp 上形成短时高 pps 突发（还含重试轮与 walk 的 GetNext 链），在边界/OT 网络 IDS 与流量基线中比单次 `snmpwalk` 更容易产生告警，务必先在隔离实验台验证限速参数。

## 来源与许可

- net-snmp 5.9.x、onesixtyone 在 Kali Rolling 2026.x 实测；工具许可按各自上游仓库；项目补写部分许可 MIT。
- R-KALI-151 补写来源（取得 2026-12-29，静态核对未发包）：Kali 源包 `onesixtyone` `0.3.4-1`（<https://http.kali.org/kali/pool/main/o/onesixtyone/>，`onesixtyone_0.3.4.orig.tar.gz` SHA-256 `8ec730cce33daed24b3b09296f77c91f29cd34b49905daeff0bd86556549c6aa`、`debian.tar.xz` SHA-256 `69cd944d75419f8b90ec9543be8c43abee48f8eb6730708861df19116f86db2e` 均与 `.dsc` 核对一致）中的 `onesixtyone.c`（`usage()`、`getopt` 选项串、`read_communities`、`add_host`、`read_hosts`、`init_options`、`build_snmp_req` 版本字节、`parse_snmp_*`、`receive_snmp`、`main` 收尾 5000 ms 与退出码）、`debian/onesixtyone.1`、`README.md`；上游仓库 <https://github.com/trailofbits/onesixtyone>（GPL-2+）。Kali 源包 `braa` `0.90.1-1`（<https://http.kali.org/kali/pool/main/b/braa/>，`braa_0.90.1.orig.tar.gz` SHA-256 `d0ed5f612783cc7a0d1086ea0cd45fd8622053874b2f39c72ca7af7cd0b57651`、`debian.tar.xz` SHA-256 `d2fdb6993132e26bb469f92220066c66b028a1dca164432795a9500a3161bdb1` 均与 `.dsc` 核对一致）中的 `braa.c`（`help` 选项文本、`getopt` 串、默认值、`-f`/`-a` 与退出码）、`queries.c`（`bapp_rangesplit_query`、`bapp_make_hash` GET/WALK/SET 分支、`bapp_sendmessage` GetBulk/GetNext）、`braaoids.c`（`braa_OID_CreateFromString` 前导点要求）、`queries.h`（`DEFAULT_XDELAY` 20000）、`braa.1`、`README`；上游 <https://github.com/mteg/braa>（GPL-2+，版权 `2003-2024 Mateusz 'mteg' Golicz`）。补写文字 MIT。- net-snmp 5.9.x、onesixtyone 在 Kali Rolling 2026.x 实测；工具许可按各自上游仓库；项目补写部分许可 MIT。
