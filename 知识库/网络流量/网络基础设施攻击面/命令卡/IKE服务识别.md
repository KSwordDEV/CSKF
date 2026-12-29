# IPsec/IKE VPN 服务端识别（R-KALI-162）

- 服务：IPsec VPN 的 IKE/ISAKMP 服务（IKEv1 Main/Aggressive 与 IKEv2 IKE_SA_INIT） ｜ 端口：500/udp（ISAKMP，`isakmp`）、4500/udp（NAT-T IKE，`nat-t-ike`）；可选 TCP 自定义端口不在本卡主流程 ｜ 动作：探测 IKE 端点存活、区分握手与 Notify 响应、读取阶段一提议与厂商/退避指纹、核对 IKEv2 支持与 Aggressive PSK 参数捕获边界 ｜ 工具：`ike-scan`、`psk-crack`、`nmap`（NSE `ike-version`） ｜ 适用系统与版本：Kali Rolling（ike-scan 包 1.9.5-2，核对上游 tag 1.9.5 源码与 Kali `--help`）；Nmap 核对 v7.991 的 `ike-version.nse`、`shortport.lua` 与 `nmap-services` ｜ 前提：仅限书面授权与隔离环境；主动 IKE 探测会向目标发送阶段一请求并可能触发防火墙/VPN 网关日志与告警；绑定 UDP 500 源端口需 root/SUID root，非 root 可用 `-s 0`（部分对端不接受非 500 源端口）；`--pskcrack`/`-P` 只针对 Aggressive Mode PSK 且限单目标 ｜ 占位符：`<TARGET_IP>`、`<HOSTS_FILE>`、`<PSK_FILE>`、`<WORDLIST>`、`<VPN_GROUP>` ｜ 证据状态：文档核对

## UDP 500/4500 端口探测与脚本识别

`nmap -sU -Pn -p 500,4500 <TARGET_IP>`
条件：先用 UDP 扫描核对 500 与 4500 端口可达性；需要 root/特权账户运行 `-sU`。
作用：`-sU` 发送 UDP 探针、`-Pn` 跳过 ICMP 主机发现、`-p 500,4500` 指定两端口；nmap-services 把 500/udp 标为 `isakmp`、4500/udp 标为 `nat-t-ike`（不是 `isakmp`）；目标不回包且边界不返回 ICMP 不可达时结果为 `open|filtered`，不单独代表端口开放或关闭。
`nmap -sU -Pn -sV -p 500 --script ike-version <TARGET_IP>`
条件：对 500/udp 已响应或疑似提供 IKE 的授权目标做厂商与版本线索确认；需 root/特权账户运行。
作用：NSE `ike-version` 依次尝试 Aggressive Mode 与 Main Mode 请求（脚本说明共发 4 个包、覆盖多组 transform），收到有效 IKE 响应时调用 `set_port_state` 把端口标为 `open`，并输出 `vendor_id`、`attributes`、`unmatched_ids`，匹配到厂商或属性特征时写入 `port.version`（`hardmatched`）与 `Service Info`；脚本 `portrule` 是 `shortport.version_port_or_service(500, "isakmp", "udp")`，要求 500/udp 或服务名 `isakmp` 的 UDP 端口状态为 `open`/`open|filtered`，且 `version_intensity` ≥7（默认 7，用 `--version-intensity` 调到 7 以下会不执行）；只扫 `-p 4500` 且未 `-sV` 识别为 `isakmp` 时不会触发该脚本。

## ike-scan 模式与版本识别

`ike-scan <TARGET_IP>`
条件：基础 IKEv1 Main Mode 探测（默认即 Main Mode，`ISAKMP_XCHG_IDPROT`，不加模式开关）；默认源/目的端口均 UDP 500，非 root 需配合 `-s 0`。
作用：按默认 transform 集发送第一阶段请求；返回 SA 显示 `Main Mode Handshake returned` 并带 `HDR=(CKY-R=...)` 与 `SA=(Enc=... Hash=... Auth=... Group=...)`，返回通知显示 `Notify message 14 (NO-PROPOSAL-CHOSEN)` 这类十进制码与名称；末尾汇总 `Ending ike-scan 1.9.5: ... hosts scanned ... returned handshake; ... returned notify`，正常结束恒返回 0（`main` 末尾 `return 0`），0 握手时退出码也是 0。
`ike-scan -M -A <TARGET_IP>`
条件：对照检查目标是否开放 IKEv1 Aggressive Mode，并把多条负载解码分行便于阅读时使用。
作用：`-A`（`--aggressive`）切到 Aggressive Mode（`ISAKMP_XCHG_AGGR`）；`-M` 是 `--multiline`（仅把负载解码改为换行加 TAB 输出），不是 Main Mode，Main Mode 本身就是默认；握手成功显示 `Aggressive Mode Handshake returned`，后续负载出现 `VID=` 十六进制值及括号内厂商特征名（仅取第一个匹配正则的条目，无匹配时只有 `VID=` 值）。
`ike-scan -M -A -n <VPN_GROUP> <TARGET_IP>`
条件：对需要组名/身份标识才继续响应的 Aggressive VPN 端点核对组名是否被接受；仅在已授权测试环境使用。
作用：`-n`（`--id`）指定身份值（字符串或 `0x` 前缀十六进制），`-y`（`--idtype`）指定 RFC 2407 ID 类型（默认 3，`ID_USER_FQDN`）；源码对 `-n` 与非标 `-y` 在非 Aggressive 模式下都会向 stderr 打 `WARNING` 提示不生效（配 `-2` 时也打），`-g` 在非 Aggressive 且 IKEv1 时打 `WARNING`（`-g` 对 IKEv2 仍有效），均为警告不退出，因此 `-n`/`-y` 主要用于 Aggressive 场景。
`ike-scan -M -2 <TARGET_IP>`
条件：识别目标是否支持 IKEv2（IKE_SA_INIT）而非只支持 IKEv1；1.9.5 帮助将 `-2`/`--ikev2` 标为 experimental。
作用：`-2` 设 ISAKMP 头版本 `0x20`、Initiator 标志 `0x08`、交换类型 `IKE_SA_INIT`；与 `-A` 同给会报错退出 1：`ERROR: You can not specify both aggressive mode and IKEv2.`；配 `-a`/`--trans` 会告警 `IKEv2 does not support custom proposals.`（1.9.5 的 IKEv2 只发送默认提议）；接收解码按返回包自动判断 IKE/IKEv2，返回头版本为 `0x20` 时 `HDR=` 中出现 `IKEv2`。

## NAT-T、源端口与节奏控制

`ike-scan -M --nat-t <TARGET_IP>`
条件：链路过 NAT 或需测试 UDP 4500 上的 RFC 3947 NAT-T 封装 IKE 时使用。
作用：`--nat-t` 在出站包前加 non-ESP marker、接收时剥离 marker，并在参数解析当场把源端口与目的端口默认值都改为 4500（4500 大于 1024，绑定本身不要求 root）；若还要改 `-s`/`-d`，必须写在 `--nat-t` 之后，写在前面的 `-s`/`-d` 会被 `--nat-t` 覆盖回 4500。
`ike-scan -s 0 -r 3 -t 800 -b 1.5 -B 56000 <TARGET_IP>`
条件：当前用户无权绑定 1024 以下源端口，或需要显式限制探测速率/超时避免被目标限速丢弃时使用。
作用：`-s 0` 令 `bind` 使用端口 0 由内核分配临时源端口，避开源码中默认绑定 500 失败时的 `ERROR: Could not bind network socket to local port 500` 与 `EACCES` 退出（但 `--help` 明确提示部分 IKE 实现只回应源端口 500 的客户端）；`-r`（`--retry`）是每主机总尝试次数（默认 3，不是额外重试次数），`-t`（`--timeout`）初始每主机超时毫秒（默认 500），`-b`（`--backoff`）每次超时后乘的退避系数（默认 1.50），`-B`（`--bandwidth`）期望出站带宽 bit/s（默认 56000，`K`/`M` 为十进制 1000/1000000 倍）；`-i`（`--interval`）与 `-B` 同设时，只要 `-i` 非 0 且 `-B` 不等于默认 56000 就报 `ERROR: You cannot specify both --bandwidth and --interval.` 并退出 1。

## 列表输入与重传退避指纹

`ike-scan -f <HOSTS_FILE> -o20`
条件：需要按目标清单批量识别并把重传间隔与已知实现退避模式比对时使用；必须确认清单在授权范围内。
作用：`-f` 从文件读取目标（每行一个；`-f -` 读标准输入；给定 `-f` 时源码 `if (filename_flag)` 分支只读文件，命令行上另写的位置目标会被忽略），支持单 IP/主机名、`IP/bits`、`IP:NetMask`、`IPstart-IPend`，网段写法包含网络与广播地址；`-o20`（`--showbackoff`）在最后收包后额外等待 20 秒收集重传包，短选项可选值必须紧贴字母写（`-o25` 而非 `-o 25`，否则 `25` 被当成目标主机；长选项写 `--showbackoff=25`，不带值默认 60 秒）；只对收到响应的主机输出 `IKE Backoff Patterns:` 时间差表，以及以目标 IP 和制表符开头的 `Implementation guess: ...` 行（不命中打 `UNKNOWN`，未加载模式打 `UNKNOWN - No patterns available`）；`-p` 指定退避模式文件（默认 `/usr/share/ike-scan/ike-backoff-patterns`）必须配 `-o`，否则 stderr 告警不生效；`-u`（`--fuzz`，默认 500ms）容差放大会提高误判风险。退避表数据列依次为接收序号、绝对收包时间（秒.微秒）及与上一包的间隔（秒.微秒）。

## Aggressive PSK 参数捕获与离线核对边界

`ike-scan -M -A -P<PSK_FILE> <TARGET_IP>`
条件：已获书面授权对单个 Aggressive Mode + PSK 端点做参数捕获与弱口令风险评估；`-P` 可选文件名必须用短选项紧贴（`-P<PSK_FILE>`）或长选项等号（`--pskcrack=<PSK_FILE>`），扫描结束落盘时以 `"w"` 打开会覆盖同名文件。
作用：源码 `case 'P'` 在可选参数为空时把输出目标置为 stdout，非空时记为文件路径；带文件名分支只向文件写一行九段冒号分隔的十六进制 `g_xr:g_xi:cky_r:cky_i:sai_b:idir_b:ni_b:nr_b:hash_r`（不写表头），且只有收到含 `hash_r` 的完整响应（`psk_values.hash_r != NULL`）才会在结束阶段创建并写入文件；`ike-scan` 返回 SA 握手但未含完整哈希参数时不生成参数文件，RSA 签名认证或 Main Mode 不产生此 PSK 参数。
`psk-crack -d <WORDLIST> <PSK_FILE>`
条件：对上一步文件在本地做纯离线字典核对（不再向目标发包），验证参数文件可读或检查自有测试 PSK 强度；Nortel Contivity 专有哈希需另加 `-u` 指定用户名且不能与标准格式条目混在一个文件里跑。
作用：`psk-crack` 按哈希长度自动区分 MD5（16 字节）与 SHA1（20 字节），`-d` 指定字典（默认 `/usr/share/ike-scan/psk-crack-dictionary`，`-d -` 读 stdin），未加 `-d` 而用 `-B` 时为暴力模式（`-B` 最大长度、`-c` 字符集默认 `0123456789abcdefghijklmnopqrstuvwxyz`）；命中输出 `key "..." matches MD5 hash ...`（或 `SHA1`），未命中输出 `no match found for MD5 hash ...`，跑完无论是否命中都 `return 0`，必须按文本判断；文件里出现非空且非 `#` 开头的行（例如 stdout 表头）时 `sscanf` 凑不够 9 段会报 `ERROR: Expected 9 colon-separated fields, found ...` 并以 `EXIT_FAILURE` 退出，没有任何有效参数时报 `ERROR: No pre-shared keys to crack` 退出 1。

## 预期输出与失败分支

- 候选清单示例 `ike-scan -M -A -P <TARGET_IP>` 的实际语义：`-M` 是多行排版而非 Main Mode，`-A` 已把模式切到 Aggressive，`-P` 短选项可选参数未紧贴时 `optarg == NULL`（GNU getopt 对 `P::` 的既有行为），因此 `<TARGET_IP>` 仍是位置目标、参数输出到 stdout。单目标时它能跑，但输出到 stdout 的内容会先打印一行 `IKE PSK parameters (g_xr:g_xi:cky_r:cky_i:sai_b:idir_b:ni_b:nr_b:hash_r):` 表头，直接 `> <PSK_FILE>` 重定向后会被 `psk-crack` 当成非注释行解析而报 `ERROR: Expected 9 colon-separated fields` 退出；若把文件名写成 `-P <PSK_FILE> <TARGET_IP>`（分开写），`<PSK_FILE>` 也会被当成额外目标主机，多出一个非目标地址探测，或直接触发 `ERROR: You can only specify one target host with the --pskcrack (-P) option.`（退出码 1）。
- 其他 `-P` 失败分支：未加 `-A`（默认 Main Mode）时 stderr 打印 `WARNING: The --pskcrack (-P) option is only relevant for aggressive mode.` 并把 `psk_crack_flag` 清零（既不写文件也不输出 PSK 参数）；`-P` 生效且目标数为多个（含用分开写的 `-P <PSK_FILE>` 多出目标）时报错退出 1；未收到完整哈希时不调用 `print_psk_crack_values`，同名旧 `<PSK_FILE>` 不会被新建（若目录下本就有旧文件也不会被覆盖清空，必须注意不要把上次残留文件当本次结果）。
- 退出码边界：正常跑完（无论 0 主机响应、只有 notify、还是只有部分握手）`ike-scan` 与 `psk-crack` 都返回 0；致命参数/系统错误（选项互斥、多目标 `-P`/`-T`、`bind` 失败、无法打开文件、`--tcp` 连接超时/被拒 `ERROR: TCP connect`）经 `err_msg`/`err_sys` 走 stderr 并 `exit(EXIT_FAILURE)`（1），`usage(EXIT_FAILURE, ...)` 在缺少目标且未给 `-f` 时打印简版 Usage 到 stderr 退出 1。`ike-scan -V`/`--version` 与 `-h`/`--help` 退出码均为 0，但版本号和帮助全文（含 `Usage:` 行）都通过 `fprintf(stderr, ...)` 写到 stderr 而非 stdout（用管道过滤时要先 `2>&1` 合并才能抓到）。
- 服务存活与提议拒绝：只有首个响应包写入逐主机结果段，汇总项 `returned handshake` 只统计首负载为 SA（含 `ISAKMP_NEXT_V2_SA`）的主机；`Notify message` 计入 `returned notify` 不计入 handshake，但它已经证明目标在应答 IKE（例如 `Notify message 14 (NO-PROPOSAL-CHOSEN)` 表示默认提议集不被接受，可用 `-a 5,2,1,2` 即 3DES-CBC/SHA1/PSK/DH Group 2 或新格式单引号包裹 `'(1=5,2=2,3=1,4=2)'` 重试；带括号写法不加引号可能被 shell 解析报错）。源地址不同的响应会在目标 IP 后用圆括号附上真实来源地址（非 TCP 模式且源 IP 与目标 IP 不同时），可能是多宿主网关或中间转发设备。
- 厂商与版本判读：`VID=` 括号内名称与 `Implementation guess` 都来自本地模式库正则/退避匹配，命中即给标签，不等于已验证精确固件版本；退避匹配默认容差（`-u`，默认 500ms）过大或网络抖动时会误配，`UNKNOWN` 也不等于非 VPN 设备。nmap `ike-version` 未收到有效响应时内部 `get_version` 返回 `false`、`action` 不返回脚本结果表，只保留 `-sU`/`-sV` 的端口表，不代表端口一定关闭。
- 少见 TCP 分支：`-T`/`--tcp` 用 TCP 代替 UDP，可选值 `1` 为 RAW IKE over TCP（Checkpoint，默认）、`2` 为 Encapsulated IKE over TCP（Cisco），短选项同样须紧贴（`-T2`），且 `-T` 不改默认目的端口 500（需要非默认端口要另给 `-d`，例如 Cisco 环境按其部署端口指定），多目标与 `-T` 同用报 `ERROR: You can only specify one target host with the --tcp option.` 退出 1；`-O`（`--tcptimeout`）设 TCP connect 超时秒数（默认 10）。绝大多数 IPsec 只走 UDP，常规识别优先走 UDP 500/4500。

## 对应检测观测

- 边界防火墙、VPN 网关与 IDS：来自单一源 IP（源端口常为 500，或 `-s 0` 时的临时端口）向多个目标 UDP 500/4500 的短时连续 ISAKMP/IKE_SA_INIT 请求；`-A` 或 `-P` 会产生 Exchange Type 为 Aggressive Mode 的首包，配合大量不同提议或重复重传容易触发 IKE 扫描/Aggressive Mode 探测特征规则。
- VPN 设备与应用日志：阶段一协商失败、`NO-PROPOSAL-CHOSEN`、身份/组名不匹配、重复重传计数升高；Nmap `ike-version` 与 `ike-scan` 默认提议集、Vendor ID 请求节奏可作为辅助线索，但 NAT 出口共享 IP 下需结合时间窗与授权任务单关联，不能只凭源端口 500 判定为攻击。
- 测试机本地痕迹：`ike-scan`/`psk-crack`/`nmap` 进程与命令行参数；`<PSK_FILE>` 与 `<WORDLIST>` 属于敏感材料（含握手哈希参数），`<PSK_FILE>` 由 `ike-scan` 以覆盖模式写入，测试后按授权约定清理；相关场景参考 [隧道与 VPN](../隧道与VPN/README.md)、[管理端口开放探测](管理端口开放探测.md)、[OpenVPN配置与连通性检查](OpenVPN配置与连通性检查.md)、[WireGuard配置与接口检查](WireGuard配置与接口检查.md)。
- 检测规则与日志映射：见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 与 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；本卡证据状态为 `文档核对`：仅按上游固定版本源码、手册与 Kali 工具页核对命令、默认值、输出格式与退出码，未对真实目标执行 IKE 扫描或口令测试，未复制上游源码入正文。
- 来源：ike-scan 上游 tag `1.9.5`（提交 `708849619a61fa610e44a921914d246312e16190`）`ike-scan.c`（`long_options`、`short_options` 中 `o::`/`P::`/`T::` 可选参数、`case OPT_NAT_T` 端口顺序覆盖、默认端口与重试/超时/退避宏引用、参数校验 791-804 行、收尾 `print_psk_crack_values` 与 `return 0`）、`isakmp.c`（`process_isakmp_hdr`、`process_sa`、`process_vid`、`process_notify`、`print_psk_crack_values` 的 `fopen(...,"w")` 与 stdout 表头分支）、`error.c`（`err_msg`/`err_sys` `exit(EXIT_FAILURE)`，`err_print` 输出到 stderr）、`psk-crack.c`（`load_psk_params` 跳过 `#` 与空行、9 段 `sscanf` 校验、命中/未命中文本与 `return 0`），<https://github.com/royhills/ike-scan/tree/1.9.5>；Kali `ike-scan` 工具页（版本 1.9.5、`ike-scan`/`psk-crack` 二进制与 `--help`/`psk-crack -h` 文本）与包跟踪页（`1.9.5-2`），<https://www.kali.org/tools/ike-scan/>、<https://pkg.kali.org/pkg/ike-scan>；上游 `ike-scan.1`（发现与退避/Vendor ID 指纹说明、许可转载条款），<https://github.com/royhills/ike-scan/blob/1.9.5/ike-scan.1>。
- Nmap 来源：tag `v7.991` 的 `scripts/ike-version.nse`（`portrule = shortport.version_port_or_service(500, "isakmp", "udp")`、发送 Aggressive/Main 请求、`set_port_state(..., "open")` 与 `set_port_version` 条件）、`nselib/shortport.lua`（`portnumber`/`service` 默认协议与状态、`version_port_or_service` 默认 rarity 7 与 `version_intensity` 判断）、`nmap-services`（500/udp `isakmp`、4500/udp `nat-t-ike`），<https://github.com/nmap/nmap/tree/v7.991>；协议背景参考 RFC 2408、RFC 2409、RFC 3947 与 RFC 4306（IETF，<https://www.rfc-editor.org/>）。
- 许可与适用条件：ike-scan 源码为 GPL-3.0-or-later（附 OpenSSL 链接例外，见源文件头），`ike-scan.1` 允许保留版权声明且免版税转载/修改；Nmap 脚本与库按 Nmap 上游许可（`ike-version.nse` 标注 `Same as Nmap`，见 <https://nmap.org/book/man-legal.html>）；RFC 文本按 IETF Trust 条款。取得日期 2026-12-29；适用条件为 Linux/Kali Rolling 授权环境，非 Linux 平台（Cygwin/其他 Unix）模式文件路径与原始套接字权限可能不同。
