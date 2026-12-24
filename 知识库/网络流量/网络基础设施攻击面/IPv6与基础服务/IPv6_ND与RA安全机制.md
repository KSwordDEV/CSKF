# IPv6 ND、RA、SLAAC 与 DHCPv6 安全机制（R-DEEP-113）

- 范围：IPv6 邻居发现（ND）、路由器通告（RA）、无状态地址自动配置（SLAAC）、RA 内 DNS 选项（RDNSS/DNSSL）、DHCPv6（RFC 8415）的报文与状态机制，以及 RA Guard、DHCPv6-Shield、ND Snooping / SAVI 的防护边界与双栈隔离差异。
- 与已有材料的关系：本卡细化 [IPv6 分段绕过与攻击面（R-AUDIT-36）](../分段绕过与IPv6/README.md) 中 RA/DHCPv6 部分的机制细节与客户端实现核对；IPv6 分片绕过链路与字段拆解不在此重复。只读连通性检查见 [IPv6 地址路由与连通性检查](../命令卡/IPv6地址路由与连通性检查.md)，二层接入侧保护见 [VLAN 与 STP 保护机制](../二层与叠加/VLAN与STP保护机制.md)。
- 安全边界：本文所有命令与配置均为隔离授权实验环境中的**只读观测或文档级配置样例**，未实际发送伪造 RA/NA/DHCPv6 报文、未运行攻击工具；示例前缀只用 `2001:db8::/32` 与链路本地 `fe80::/10`，IPv4 只用文档段 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24` 和私网 `192.168.0.0/16`。占位符一律用 `<IFACE>`、`<LOG_SINCE>` 等大写蛇形形式。导入与检索本文不执行任何代码。
- 证据状态：`文档核对`（RFC 官方 HTML 快照与开源实现源码逐行核对，未做抓包或设备运行验证）。

## 机制与材料拆解

### 1. ND 与 RA：可信前提只是“同链路、未被路由”，不是身份认证

RFC 4861 官方快照复用同库原件 [RFC4861.html](../分段绕过与IPv6/上游原文/文档/RFC4861.html)（行号基于该快照）：

- **Hop Limit 255 是链路内边界而非防伪凭证**：RFC 4861 明确写出“the Hop Limit field of IPv6 packets ... 255 ... makes ND immune to off-link attackers”（第 859 行）；RA 的 IP 字段规定 `Source Address` 为发送接口分配的地址、`Destination Address` 通常为 all-routers 组播、`Hop Limit 255`（第 989–999 行）；NA 的 `Hop Limit` 同样为 255（第 1303 行）。同广播域内的攻击者直接满足全部 IP 层检查，过滤只能下沉到二层接入端口与报文内容策略。
- **RA 三个关键开关决定主机走向**：`Cur Hop Limit` 在第 1041 行；`M`（Managed Address Configuration）置位表示地址可通过 DHCPv6 获得（第 1084–1086 行），且 `M` 置位时 `O` 冗余（第 1088–1090 行）；`O`（Other Configuration）表示主机应从 DHCPv6 获取 DNS 等其他配置（第 1092–1096 行）；两者都不置位时不经 DHCPv6 取信息（第 1098–1099 行）。`Router Lifetime` 字段最大 65535，但 RFC 4861 发送规则将其上限压到 9000 秒，`0` 表示不作为默认路由器（第 1105–1112 行）——伪造 RA 把合法路由器 `Router Lifetime=0` 通告出去即可触发默认网关漂移，与 VRRP 中 Priority 0 快速让位（见 [VRRP 与 HSRP 首跳冗余机制](../路由协议安全/VRRP与HSRP首跳冗余机制.md)）形成协议对照。
- **邻居缓存状态机与 NA 覆盖位**：Neighbor Cache 状态含 `INCOMPLETE`（第 1925、3887 行）、`REACHABLE`（第 3893 行），以及 `STALE` 到期后进 `DELAY` 定时器、超时再发单播 NS 探测进 `PROBE` 的迁移（第 5019–5021 行）。NA 的 ICMP Type 为 136（第 1307 行），其三个标志位：`R` 表示发送方是路由器，供邻居不可达检测识别“路由器变主机”（第 1313–1316 行）；`S` 表示响应 NS 的 Solicited 应答，MUST NOT 在组播或主动单播 NA 中置位（第 1318–1324 行）；`O`（Override）置位时覆盖现有缓存表项并更新链路层地址，不置位则不更新已知链路层地址（第 1326–1334 行）。因此**非请求组播 NA + `O=1`** 或冒充合法网关 MAC 的 NA 是邻居缓存投毒的直接手段；`O=0` 并非免疫，因为攻击者仍可通过先答 NS 竞争填充条目。

### 2. SLAAC 与 DAD：RA 处理顺序、前缀长度约束与 DAD 被动弱点

RFC 4862 官方快照复用 [RFC4862.html](../分段绕过与IPv6/上游原文/文档/RFC4862.html)：

- §5.5.3 Router Advertisement Processing（第 974–1035 行）对每个 Prefix-Information 选项依次判定：
  - `a)` Autonomous 标志未置位则静默忽略（第 978–979 行）——所以关闭 SLAAC 不仅看主机开关，还看 RA 的 `A` 位；
  - `b)` 前缀为 link-local 前缀则静默忽略（第 981–982 行）；
  - `c)` `preferred lifetime > valid lifetime` 则静默忽略（第 984–986 行）；
  - `d)` 前缀不在已有 SLAAC 地址列表中且 `Valid Lifetime != 0` 时，用通告前缀拼接接口标识符生成地址（第 988–1000 行）；**前缀长度与接口标识符长度之和 MUST 等于 128，否则 MUST 忽略该选项**（第 1009–1015 行）。这意味着通告非 `/64` 前缀（如 `/80`）在标准主机上不会生成 SLAAC 地址，却可能影响 on-link 判定（第 1021–1024 行），形成“看似未生效但流量已被引走”的边界情况。
- **DAD（Duplicate Address Detection）**：定义在 §5.4（目录项第 69 行、正文第 645 行起）。地址在通过唯一性验证前处于 `tentative` 状态（第 265–270 行），节点对 tentative 地址发 NS 探测目标（第 408–411 行），链路上其他节点收到后回 NA 即判冲突。两个安全含义：一是伪造 NA 应答他人 DAD 探测可阻断合法地址配置（DAD DoS）；二是纯被动监听 NS/NA 学到的绑定表，在 DAD 完成前并不等同于“已授权使用该地址”。

### 3. RDNSS / DNSSL：RA 内 DNS 劫持独立于 M/O 标志

任务书常把 DNS 下发只挂在 DHCPv6 上，实际 RA 自身即可下发递归 DNS：

- **RFC 版本更替**：本目录同时归档 [RFC6106.html](上游原文/文档/RFC6106.html) 与 [RFC8106.html](上游原文/文档/RFC8106.html)。RFC 8106 明确 `obsoletes RFC 6106`，原因是把 DNS RA 选项的默认 Lifetime 提高到至少 `3 * MaxRtrAdvInterval`，以减少丢包率较高链路上选项过期的概率（[RFC8106.html 第 16–24 行](上游原文/文档/RFC8106.html)）。RFC 8106 规定 `Lifetime` 默认 SHOULD 至少为 `3 * MaxRtrAdvInterval`，`0xffffffff` 表示无限，`0` 表示这些 RDNSS 地址 MUST 不再使用（第 315–323 行）。
- **源码印证差异**：`radvd` 的 [defaults.h 第 84–100 行](上游原文/radvd/defaults.h) 注释对比两版：RFC 6106 规定边界 `MaxRtrAdvInterval <= Lifetime <= 2*MaxRtrAdvInterval` 但不给默认值，RFC 8106 不设这些边界但建议默认 `3 * MaxRtrAdvInterval`；radvd 两者实际默认宏 `DFLT_AdvRDNSSLifetime` / `DFLT_AdvDNSSLLifetime` 均为 `3 * MaxRtrAdvInterval`（第 86、99 行），`DFLT_FlushRDNSSFlag` 与 `DFLT_FlushDNSSLFlag` 默认均为 1（第 87、100 行）。
- **安全结论**：即便网络刻意采用纯 SLAAC（`M=0, O=0`）并部署了 DHCPv6-Shield，攻击者 RA 携带 RDNSS / DNSSL 选项依然能把受害主机的 DNS 指向攻击者递归服务器；只有 RA 入口过滤（RA Guard / RA 白名单）或关闭主机对非授权 RA 的处理才能阻断，DHCPv6-Shield 对此完全无效。

### 4. 客户端与服务端实现核对：dhcpcd 与 radvd

- **dhcpcd 的 RA 接收校验（客户端视角）**，见 [ipv6nd.c](上游原文/dhcpcd/src/ipv6nd.c)：
  - 第 1052–1053 行：若 `hoplimit != 255` 直接 `logerrx("invalid hoplimit(%d) in RA from %s", ...)` 拒绝——客户端确实落实了 Hop Limit 255 校验；
  - 第 1205–1209 行：读取 `nd_ra_router_lifetime` 与 `nd_ra_curhoplimit`（后者为 0 时回退 `IPV6_DEFHLIM`）；注意 `Cur Hop Limit=0` 被客户端解释为采用默认值而非报错；
  - 第 1110–1150 行与第 1243 行附近：通过 `dho_policy` 对每个 RA 选项执行 allow / reject / require 策略检查，说明客户端具备按选项类型过滤 RDNSS 等选项的能力，默认策略下外部伪造 RDNSS 仍会被接受；
  - 第 1547–1552 行的分支顺序最关键：`if (rap->flags & ND_RA_FLAG_MANAGED) { ... dhcp6_start(ifp, DH6S_REQUEST) } else if (rap->flags & ND_RA_FLAG_OTHER) { ... dhcp6_start(ifp, DH6S_INFORM) }`——与 RFC 4861“M 置位使 O 冗余”一致，攻击者只需把 `M` 置 1 就能迫使原本无状态的主机进入有状态 DHCPv6 Request 流程。
- **dhcpcd 配置面默认值**，见 [dhcpcd.conf.5.in](上游原文/dhcpcd/src/dhcpcd.conf.5.in)：`dhcp6` 在接口上默认开启（第 256–257 行），`ipv6` 默认开启（第 260–261 行）；`inform6` 执行 DHCPv6 Information Request（不请求地址但允许请求其他选项），通常在 RA 指示时自动执行，只有不处理 RA 时才需手动配置（第 290–298 行）；`ipv6rs`（启用 RS 发送）默认开启（第 519–522 行）；`slaac hwaddr|private|token ...` 选择接口标识符生成方式，`private` 生成 RFC 7217 地址，`temporary` 额外生成临时地址（第 736–746 行）；`duid` 支持 `ll|lt|uuid|value`，持久化保存到 `@DBDIR@/duid`（第 218–224 行）——DUID 是稳定标识符而非认证秘密，嗅探后可被直接重放。
- **radvd 配置边界与发送字段**，见 [defaults.h](上游原文/radvd/defaults.h)、[radvd.conf.5.man](上游原文/radvd/radvd.conf.5.man) 与 [send.c](上游原文/radvd/send.c)：
  - 默认与范围（defaults.h 第 34–35、44、141、145、147 行）：`DFLT_MaxRtrAdvInterval` 为 600 秒，`DFLT_MinRtrAdvInterval` 为其 0.33 倍，`DFLT_AdvDefaultLifetime` 为 `max(1, 3.0*Max)`；`MIN_MaxRtrAdvInterval` 为 4 秒，`MinRtrAdvInterval` 上限为 `0.75*Max`。
  - 手册关键字：`AdvSendAdvert on|off`（radvd.conf.5.man 第 202–210 行）控制是否主动发 RA；`AdvManagedFlag`（第 294 行）与 `AdvOtherConfigFlag`（第 304 行）对应 `M`/`O`；`AdvDefaultLifetime`（第 358–374 行）允许 `0` 或 `MaxRtrAdvInterval` 到 65535，默认 `3*Max` 且最小 1 秒；同页还有 `AdvDefaultPreference low|medium|high`（第 374 行）。
  - 发送代码：send.c 第 225–227 行设置 `nd_ra_curhoplimit` 及 `ND_RA_FLAG_MANAGED` / `ND_RA_FLAG_OTHER`；第 702 行写入 RDNSS Lifetime（`htonl`）；第 923 行附加 Source Link-Layer Address 选项，第 937–940 行附加 MTU 选项；第 1183–1184 行在选项超出最大 RA 尺寸时告警并引用 RFC 6980——提示“巨型/分片 RA”在实现侧被视为需要规避的异常形态。

### 5. DHCPv6（RFC 8415）：端口、报文类型、Rapid Commit 与 Reconfigure

以 [RFC8415.html](上游原文/文档/RFC8415.html) 为准：

- **传输端口**：客户端用 UDP 546，服务器与中继代理用 UDP 547（第 1293–1297 行）。判断“面向客户端的服务器报文”与“面向服务器的中继/客户端报文”不能只看 546/547 目的端口，还要看外层封装（RELAY-FORW / RELAY-REPL）与 IPv6 扩展头链。
- **13 种报文类型**（第 1306–1410 行）：

| 值 | 名称与行号 | 安全关注点 |
| --- | --- | --- |
| 1 / 2 / 3 | `SOLICIT`（1306）、`ADVERTISE`（1309）、`REQUEST`（1314） | 伪造 `ADVERTISE` 抢答合法服务器；在 Advertise 中携带误导性地址/前缀寿命 |
| 4 / 5 / 6 | `CONFIRM`（1319）、`RENEW`（1325）、`REBIND`（1345–1350） | 伪造 `REPLY` 拒绝续租（让主机提前释放地址）或应答 Rebind 改配网关侧参数 |
| 7 / 8 / 9 | `REPLY`（1352–1365）、`RELEASE`（1367）、`DECLINE`（1372–1377） | `REPLY` 既可下发租约也可仅下发其他配置；伪造 `DECLINE` 可诱导服务器把合法地址标为冲突 |
| 10 / 11 | `RECONFIGURE`（1379–1386）、`INFORMATION-REQUEST`（1388–1391） | `RECONFIGURE` 触发客户端重新走 Renew/Rebind/Information-request，是触发客户端主动外联的杠杆 |
| 12 / 13 | `RELAY-FORW`（1401–1407）、`RELAY-REPL`（1409–1410） | 把原始报文嵌套进 option 转发；多层嵌套与中继源地址信任成为过滤绕过面 |

- **关键选项编号**（同文件）：`OPTION_CLIENTID (1)`（第 5508 行）、`OPTION_SERVERID (2)`（第 5545 行）、`OPTION_IA_NA (3)`（第 5581 行）、`OPTION_IAADDR (5)`（第 5825 行）、`OPTION_ORO (6)`（第 5899 行）、`OPTION_STATUS_CODE (13)`（第 6255 行）、`OPTION_RAPID_COMMIT (14)`（第 6343 行）、`OPTION_IA_PD (25)`（第 6801 行）；附录 B 中 `23 | DNS_SERVERS` 与 `24 | DOMAIN_LIST`（第 7478–7479 行，引用 RFC 3646 见第 984–988 行）。
- **Rapid Commit 把四步压成两步**：客户端在 Solicit 中带 Rapid Commit 选项时，服务器可直接回 Reply 而跳过 Advertise（RFC 8415 第 2838–2843、3100–3114、4215–4224 行）。监听方若只把四步交互中的 `REQUEST/REPLY` 当作“已确认分配”，会漏看 `SOLICIT(Rapid Commit) → REPLY` 的短窗口；抢答的恶意服务器因此只需赢一次 RTT。
- **源地址约束（§17）**：组播报文通过正在配置的接口发送（第 2728–2731 行）；单播应答报文的源地址 MUST 是分配给该接口的地址（第 2745–2750 行）——在接入侧做“客户端源地址必须等于其已绑定地址”的检查时，DHCPv6 交互阶段（地址尚未配置，源常为链路本地 `fe80::/10`）必须豁免，否则会误杀正常租约。
- **Reconfigure 的强制认证要求**：RFC 8415 明确 “The server MUST use DHCP authentication in the Reconfigure message (see Section 20.4)” 以防拒绝服务（第 4850–4856 行）；服务器还 MUST 在 Reconfigure Message 选项中指明让客户端执行 Renew、Rebind 还是 Information-request，除规范特别允许外 MUST NOT 附带其他选项（第 4858–4863 行）。现实客户端若对未开启认证的网络直接处理 Reconfigure，属于实现偏差，应在测试中用日志/抓包核实而非假设安全。

### 6. 三类防护机制对照：RA Guard、DHCPv6-Shield、SAVI / ND Snooping

1. **RA Guard（RFC 6105，[RFC6105.html](上游原文/文档/RFC6105.html)）**
   - 可校验输入：链路层源地址、入端口、IP 源地址、前缀列表（第 245–255 行）；配置准则包括允许/禁止的链路层地址、端口、IP 源地址、前缀范围与 Router Priority（第 256–268 行），不匹配则丢弃（第 270–272 行）。
   - 无状态与有状态：无状态例子是“只允许连接路由器的端口发 RA”（第 281–286 行）；有状态学习见 §4.1（第 292–300 行），但第 458–465 行专门警告学习状态必须手工确认、学到的路由器必须核实，否则攻击者在学习窗口内先发声即被固化为合法路由器。
   - 明确失效边界（§5，第 424–434 行）：RA Guard 只有在报文必经受控二层设备时才有效，经过未受控 Hub/集线器可绕过（第 428–431 行）；**对 IPv6 隧道内封装的 RA 完全不提供保护**（第 433–434 行）。RA Guard 只管 RA，不管 NA 投毒，也不管“受信任端口上游发来的带恶意 RDNSS 前缀的 RA”。

2. **DHCPv6-Shield（RFC 7610 / BCP 199，[RFC7610.html](上游原文/文档/RFC7610.html)）**
   - 编号澄清：DHCPv6-Shield 的正确编号是 **RFC 7610**（标题即 *DHCPv6-Shield: Protecting against Rogue DHCPv6 Servers*，第 115–139 行给出概念并说明类似 RA Guard）。RFC 7353 是 BGP 路径校验安全需求文档，与本题无关，未予归档。
   - 端口配置原则（§4，第 231–236 行）：只有被显式配置为允许接收发往 DHCPv6 客户端的服务器报文的二层端口，才允许这些报文通过。
   - 五条执行规则（§5，第 240–316 行）：
     1. 必须解析**完整 IPv6 Header Chain** 判断是否为发往客户端的 DHCPv6 报文，MUST NOT 限制从包首起检查的固定字节数（第 244–255 行），以防扩展头链拉长绕过；
     2. 首片分片（Fragment Offset = 0）若未包含完整头链，MUST 丢弃并 ought to 按安全故障记录日志（第 257–271 行，依据 RFC 7112）；非首片分片可安全放行（第 281–286 行注释）；
     3. 提供“未知 Next Header 值是否丢弃”的开关，且 MUST 默认 `"drop"`（第 288–304 行）——因为未知 Next Header 可能是新扩展头，把 DHCPv6 藏在后面；
     4. 识别为发往 DHCPv6 客户端的报文时 MUST 丢弃、SHOULD 作为安全告警记日志（第 306–314 行）；
     5. 其余情况一律正常放行（第 316 行）。
   - 封装终止与绕过细节：IPv6 Header Chain 在第一个非 IPv6/非扩展头的上层头处终止（第 184–197 行），但若出现**第二个 IPv6 头（IPv6-in-IPv6 隧道）或 ESP 头**，它们被视为 Upper-Layer Header 而终止头链解析（第 197–201、205–209 行）；规则注释明确 ESP 包会被放行至目的主机（第 318–328 行）。对不支持 RFC 5722、允许重叠分片的主机仍可能残留分片绕过（第 363–368 行）。
   - 运维与范围限制：日志建议带每端口专用丢弃计数器（第 337–341 行）；§6 承认硬件快路径可能限制扫描深度，此时应默认在达到深度上限后丢弃，且提供配置项选择丢弃或放行（第 370–395 行）；RFC 本身声明不覆盖 ICMPv6 RA 攻击，也不防护针对 DHCPv6 服务器自身的拒绝服务攻击（第 397–402 行）；级联交换机场景下，下游交换机的上联口也必须放行服务器报文，因此必须在二层域**所有交换机**上启用才能生效（第 404–411 行）。

3. **ND Snooping / SAVI 绑定锚点（RFC 7039 SAVI Framework，[RFC7039.html](上游原文/文档/RFC7039.html)）**
   - RFC 7039 并非某个具体“ND Snooping 命令规范”，而是源地址验证框架，核心概念是 binding table（绑定表）与 binding anchor（绑定锚点，第 186、258–266 行，§3.2 Binding Anchors 第 304–349 行）。
   - 锚点强度差异极大（第 337–342 行）：EUI-64 / MAC 地址可被轻易伪造，不能算安全锚点；**单独使用交换机端口也不够**，因为一个端口下可能级联了多台主机/交换机。因此绑定表项必须绑定“端口 + 稳定前缀分配凭证/节点标识”等多维属性，且区分 SLAAC、DHCPv6、手工静态地址的表项生命周期。
   - 常见落地误区：把“DHCPv6 Snooping 绑定表”直接当作 ND Snooping 数据源，会漏掉所有纯 SLAAC 与链路本地地址，从而把合法 NS/NA 误判为伪造而丢弃；反过来只按 MAC 学绑定又会被 MAC 漂移/欺骗打穿。

### 7. 配置拆解（文档级样例，未在设备上执行）

下面样例中的接口名与前缀全部为占位符或文档段。`radvd` 官方 [radvd.conf.example](上游原文/radvd/radvd.conf.example) 开头注释明确写着 “serves only to demonstrate the syntax of radvd.conf, and is not meant to be used for a real radvd configuration”（示例用的是 `interface lo`、`2001:db8:1:0::/64` 和 3–10 秒高频通告），生产改写时不得原样照抄其 `lo` 接口与 6to4 段。

**样例 A：radvd 显式受管接口配置（纯 SLAAC + RDNSS 走 RA，关闭 DHCPv6 强制）**

```conf
interface <IFACE>
{
    AdvSendAdvert on;
    MaxRtrAdvInterval 60;
    MinRtrAdvInterval 20;
    AdvManagedFlag off;
    AdvOtherConfigFlag off;
    AdvDefaultLifetime 180;

    prefix 2001:db8:10::/64
    {
        AdvOnLink on;
        AdvAutonomous on;
        AdvValidLifetime 3600;
        AdvPreferredLifetime 1800;
    };

    RDNSS 2001:db8::53
    {
        AdvRDNSSLifetime 180;
    };
};
```

条件：隔离实验环境中 `<IFACE>` 为专用测试网卡，`2001:db8::53` 是实验自有递归 DNS；字段依据 [radvd.conf.5.man](上游原文/radvd/radvd.conf.5.man) 第 252–277、294、304、358–374 行及 [radvd.conf.example](上游原文/radvd/radvd.conf.example) 的 `RDNSS` 块语法，`MinRtrAdvInterval`（20）不超过 `0.75*Max`（45）的约束见 [defaults.h 第 145 行](上游原文/radvd/defaults.h)。接入交换机必须仅把该服务器下联口列为 RA 允许端口，其他接入口启用 RA Guard。
检测/噪声：客户端若同时收到其他源 MAC 发来的 RA（无论其 `AdvDefaultPreference` 或前缀是否相同），即出现多 RA 源异常；`RDNSS` 寿命固定 180 秒意味着一旦非预期 RA 把 RDNSS 改成 0，排障日志里会出现 DNS 解析中断但 IPv6 地址与默认路由仍在的现象。

**样例 B：dhcpcd 客户端按接口收敛 RA 与接口标识符来源**

```conf
interface <IFACE>
{
    ipv6rs;
    dhcp6;
    slaac private;
    # 若客户端策略配置支持按选项白名单，仅放行明确需要的 RDNSS/域名类选项；
    # 对应实现内 dho_policy 的 allow / reject / require 检查（ipv6nd.c:1110-1150）。
}
```

条件：dhcpcd 默认 `ipv6`、`ipv6rs`、`dhcp6` 均为开启（[dhcpcd.conf.5.in 第 256–261、519–522 行](上游原文/dhcpcd/src/dhcpcd.conf.5.in)）；`slaac private` 生成 RFC 7217 地址而非直接暴露 MAC 派生的 EUI-64（第 736–740 行）。本块不含 `noipv6rs`，因为关闭 RS 会使依赖 RS 触发 SLAAC 的主机在链路切换后拿不到及时 RA。
检测/噪声：`slaac private` 会让地址后缀与 MAC 不再呈现 `ff:fe` 中插关系，蓝队若用 EUI-64 反推主机 MAC 做资产关联会失败；DUID 默认持久化（`duid` 文件）保持不变，重装系统或更换网卡后才可能变化。

**防护策略核对映射（不绑定特定厂商 CLI，避免未核实的命令语法）**

| 防护点 | 规范依据 | 策略配置要点 | 必查例外与误伤面 |
| --- | --- | --- | --- |
| RA 入口过滤（RA Guard） | RFC 6105 §4–§5 | 默认接入端口禁 RA；仅显式上联/网关端口放行；有状态学习结果必须人工确认 | Hub 直连绕过、IPv6-in-IPv6 隧道绕过（RFC 6105 第 428–434 行）；网关主备切换时若用源 MAC 白名单需把虚拟 MAC 一并纳入 |
| DHCPv6 服务器报文过滤（DHCPv6-Shield） | RFC 7610 §4–§6 | 接入端口禁发往 UDP 546 的服务器报文；完整解析扩展头链；未知 Next Header 默认丢弃；首片头链不全丢弃 | 下游级联交换机的上联口要放行；硬件快路径若配了扫描深度上限，须核对超深报文是 drop 还是 pass（RFC 7610 第 393–395 行）；ESP/内层 IPv6 会终止链解析 |
| 源地址绑定（ND Snooping / SAVI） | RFC 7039 §3.2 | 绑定“端口 + VLAN + IP/前缀 + 分配方式（SLAAC 或 DHCPv6）”；给 DAD `tentative` 窗口留试探期 | 不能只靠 MAC 或单端口锚点（RFC 7039 第 337–342 行）；SLAAC 隐私临时地址与 RFC 7217 地址不在 DHCP 租约表里 |
| 双栈隔离（IPv4 与 IPv6 并行） | 本卡第 8 节对照 | 两套接入控制独立审计：IPv4 DHCP Snooping / Dynamic ARP Inspection 不会自动覆盖 IPv6 | 关闭 IPv4 或关闭 DHCPv6 不等于关闭 IPv6：SLAAC + RA RDNSS 不依赖 DHCPv6，双栈主机仍可能被纯 IPv6 RA 劫持 |

### 8. 双栈环境下的隔离差异（为什么“只管 IPv4”挡不住）

- **协议载体完全不同**：IPv4 走 ARP（广播）与 DHCP（UDP 67/68，广播域名发现）；IPv6 的网关发现走 ICMPv6 RA/RS 组播，地址解析走 ICMPv6 NS/NA 组播（solicited-node multicast），SLAAC 不需要任何服务器发地址。因此只在交换机上开了 DHCP Snooping / Dynamic ARP Inspection 而未开 RA Guard / DHCPv6-Shield，IPv6 面完全裸奔。
- **网关冗余与 ND 的耦合**：IPv4 常靠 VRRP/HSRP 虚拟 MAC 稳定 ARP 映射；IPv6 的邻居缓存同样会被 NA（尤其 `O=1` 或主动 NA）刷新，且 `R` 位被清会触发“路由器变主机”的邻居不可达检测。即便双栈配置了 VRRP/HSRP 保护 IPv4 默认网关，IPv6 攻击者只需一个高优先级 RA 或伪造 NA 就能把 IPv6 默认网关/下一跳指向自己，形成“双栈看起来都在，实则只有 IPv6 被截流”的不对称分流。
- **隧道与转换机制穿透二层防护**：RFC 6105 已声明隧道内 IPv6 不受 RA Guard 保护；RFC 7610 也把第二个 IPv6 头与 ESP 视为上层头终止解析。若接入网允许 6in4 / GRE / IPsec 或主机隧道软件，接入端口的 ND/DHCP 检查形同虚设。
- **排障读数差异**：双栈主机 IPv4 断网与 IPv6 断网常不同步。只读核对顺序建议：先读 `ip -6 addr show dev <IFACE>` 看 SLAAC 地址寿命，再读 `ip -6 route show` 看默认路由来自哪个 `fe80::` 下一跳与 `expires` 寿命，再读 `/etc/resolv.conf`（或 systemd-resolved 状态）确认 RDNSS 来源——具体只读命令卡见 [IPv6 地址路由与连通性检查](../命令卡/IPv6地址路由与连通性检查.md)。

## 检测观测与核对清单

- **关键观测信号（抓包与日志字段）**
  - ICMPv6 Type 134（RA）：记录源 MAC（帧二层源地址与 RA 的 Source Link-Layer Address 选项是否一致）、IP 源（是否为链路本地 `fe80::/10`）、`Hop Limit`（非 255 即为异常或被转发过的 RA）、`M`/`O` 标志、`Router Lifetime`（尤其 `0` 或非预期时长）、`Cur Hop Limit`、Prefix-Information 的前缀与 `Valid/Preferred Lifetime`（`Preferred > Valid` 或前缀长非 `/64`）、RDNSS / DNSSL 选项的地址与 Lifetime（Lifetime=0 或指向陌生递归服务器）、以及同一链路上 10 秒内出现的不同 RA 源地址数量。
  - ICMPv6 Type 136（NA）：`R/S/O` 三个标志组合（组播 NA 却带 `S=1` 违反 RFC 4861 第 1322–1324 行）、`Target Address` 是否等于本网关地址但 `Target Link-Layer Address` 指向新 MAC、单源 MAC 单位时间宣称的 Target IP 数量（批量 IP-MAC 映射突变）。
  - DHCPv6（UDP 546/547）：消息类型码（1–13）、`OPTION_CLIENTID`/`OPTION_SERVERID` DUID 变化、`OPTION_RAPID_COMMIT` 是否出现、`SOLICIT→REPLY` 是否跳过 `ADVERTISE`、`RECONFIGURE` 是否来自未配置认证的服务器或来自非中继的链路外地址、以及 UDP 源端口非 547 的 `ADVERTISE/REPLY`（RFC 8415 第 1293–1297 行）。
  - 防护设备日志字段：RA Guard / DHCPv6-Shield 丢弃计数器（RFC 7610 第 337–341 行建议的 per-port drop counter）、触发原因分类（头链超深、首片不完整、未知 Next Header、非授权端口服务器报文）、入端口 ID 与 VLAN。
- **误报边界**
  1. 默认网关重启或主备切换时会发主动 RA（含 `Router Lifetime` 调整）和组播 NA 刷新邻居缓存，短时间多条 RA/NA 属正常收敛，应结合源 MAC 是否属于已登记网关硬件/虚拟 MAC 判断，而非一见多源 RA 就告警阻断。
  2. DAD 阶段的 NS（源地址 `::` 未指定地址）与正常客户端 Renew 前的链路本地源地址 RA 交互不是源地址伪造，ND Snooping 不得因“源 IP 不在绑定表”直接丢弃 DAD NS。
  3. 客户端配置了 `slaac private`（RFC 7217）或临时地址后，同一主机在合法前缀下出现多个 IPv6 地址且后缀与 MAC 无 EUI-64 关系是隐私设计，不是地址盗用（dhcpcd 第 736–746 行）。
  4. DHCPv6-Shield 对首片不含完整头链的非 DHCPv6 流量在理论上存在误杀（RFC 7610 第 343–356 行自述），以及快路径扫描深度上限触发的丢弃，都应先核对计数器标签再判定为攻击。
  5. 多宿主/多路由器的合法企业网段会同时有多个 RA 源；判定标准应是“RA 源是否在该网段授权网关白名单内”，而不是“RA 源数量大于 1”。
- **ATT&CK 映射**：涉及 MITM（Adversary-in-the-Middle）与网络配置操纵（Network Service Scanning / Network Sniffing / Modify System Configuration 等相邻类别），具体 ATT&CK Technique ID 本卡未逐条在线核对，统一标记为 `写卡时核对`（不凭空写编号）。可结合 [检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 的协议日志字段落规则。
- **核对清单（接入一台新交换机或上线 IPv6 网段时逐项过）**
  1. 非授权接入端口是否默认禁发 RA 且禁发 DHCPv6 服务器报文（UDP 目的端口 546 及 RELAY-REPL），上联口是否显式最小化放行？
  2. RA 过滤与 DHCPv6-Shield 的丢弃动作是否开启日志与每端口计数器，且扫描深度/未知 Next Header 策略为 fail-closed？
  3. ND Snooping 数据源是否同时覆盖 SLAAC 与 DHCPv6，还是只接了 DHCPv6 租约表？DAD `tentative` 状态与链路本地地址是否被正确豁免？
  4. 网关 RA 是否固定了受控的 `MaxRtrAdvInterval` / `AdvDefaultLifetime` / `AdvRDNSSLifetime`，关闭 `M` 的网段是否仍被忽略 RDNSS 风险？
  5. 是否存在未受控 Hub、IPv6 隧道或双栈只防护了 IPv4 的盲区？用 [检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 对照传感器能否看到 ICMPv6 134/135/136 与 UDP 546/547。

## 来源与许可

- **自写部分**：本文正文、配置样例与核对清单为本项目原创内容，采用 MIT 许可；未执行任何伪造流量或抓包实验。
- **IETF RFC 官方 HTML 快照**（取得日期均为 `2026-12-24`，文档性质为标准/ BCP / Informational 公开规范，遵循 IETF Trust 版权与使用条款）：
  - 本目录归档：`RFC8415.html`（DHCP for IPv6，2018-11，Standard Track，原文 `https://www.rfc-editor.org/rfc/rfc8415.html`）、`RFC6105.html`（IPv6 Router Advertisement Guard，2011-02，Informational，`https://www.rfc-editor.org/rfc/rfc6105.html`）、`RFC7610.html`（DHCPv6-Shield，2015-08，BCP 199，`https://www.rfc-editor.org/rfc/rfc7610.html`）、`RFC7039.html`（SAVI Framework，2013-10，Informational，`https://www.rfc-editor.org/rfc/rfc7039.html`）、`RFC6106.html`（RA 携带 DNS 配置选项，已被 RFC 8106 取代，`https://www.rfc-editor.org/rfc/rfc6106.html`）、`RFC8106.html`（RA DNS 选项现行版，`https://www.rfc-editor.org/rfc/rfc8106.html`）。
  - 同库复用未重复归档：`RFC4861.html`、`RFC4862.html`（见 `../分段绕过与IPv6/上游原文/文档/` 及 [上游原文 README](../分段绕过与IPv6/上游原文/README.md)）。
- **开源项目源码与文档**（取得日期均为 `2026-12-24`，独立归档，不并入自写 MIT 内容）：
  - `radvd-project/radvd`：仓库 `https://github.com/radvd-project/radvd`，固定提交 `2834c1033a3cab18803b6fb5aca977cb01acaf2a`，许可为 BSD 风格带广告条款（原件 `COPYRIGHT`，见 `上游原文/radvd/COPYRIGHT`）。归档 `defaults.h`、`send.c`、`radvd.conf.5.man`、`radvd.conf.example`。
  - `rsmarples/dhcpcd`：仓库 `https://github.com/rsmarples/dhcpcd`，固定提交 `a790d68febebd1971c60587c3b9362c8b8677c56`，许可 ISC（原件 `LICENSE`）。归档 `src/ipv6nd.c`、`src/dhcp6.c`、`src/dhcpcd.conf.5.in`。
- **归档清单与校验**：完整上游出处、许可说明与文件索引见 [上游原文 README](上游原文/README.md)，SHA-256 清单见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。单文件均小于 5 MB，不含二进制与厂商闭源资料。
- **证据状态**：`文档核对`。所有行号与字段值均基于上述固定提交源码和 RFC 快照逐行读取核对；未运行 `radvd`、`dhcpcd` 或交换机过滤策略，运行期行为以 `写卡时核对` 复测为准。已知未展开项：IEEE 802.1X 接入认证细节、RFC 4941 隐私扩展完整状态机、厂商私有 RA Guard/ND Snooping 命令行未归档（故第 7 节只给规范级映射而非厂商 CLI 命令）。
