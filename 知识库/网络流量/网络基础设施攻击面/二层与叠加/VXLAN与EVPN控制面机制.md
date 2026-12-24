# VXLAN 与 EVPN 控制面机制（R-DEEP-111）

范围：对照 RFC 7348 摘录 VXLAN 封装、VNI/VTEP、UDP 端口与校验和、分片与泛洪规则；对照 RFC 7432、RFC 9136 与 RFC 9135 摘录 BGP EVPN 路由类型（RT-1 至 RT-5）、扩展团体与 ARP/ND 抑制机制；结合 FRRouting `bgpd` EVPN 源码和 iproute2 手册给出配置拆解、抓包字段与检测核对清单。

安全边界：本文用于自有或授权隔离网络的控制面机制理解与静态配置核查。不得向真实 VTEP 发送伪造的 UDP 4789 载荷或伪造 BGP EVPN 路由以投毒 FDB/ARP 表；不输出可直接打向第三方租户的流量注入步骤。示例地址仅使用文档网段（`192.0.2.0/24`、`198.51.100.0/24`、`2001:db8::/32`）或私网地址，标识符与密码均用占位符。

## 机制与材料拆解

### 1. RFC 核心条款摘录（静态核对原文与行号）

以下引文取自本目录归档的官方 HTML 快照，中文说明为本页补写，英文引号内为原文关键句。

**RFC 7348（VXLAN，[RFC7348.html](上游原文/文档/RFC7348.html)，Informational）：**

- VNI 规模与作用域：第 4.1/5 节（第 337–338、524–525 行）“Each VXLAN segment is identified through a 24-bit segment ID, termed the ‘VXLAN Network Identifier (VNI)’”，`VNI` 为 24-bit 字段——对比 802.1Q 的 12 位 VID（mstpd `MAX_VID 4094`，见 [VLAN与STP保护机制](VLAN与STP保护机制.md)），VNI 把二层广播域标识扩展到 1600 万个量级；VNI 在外层 VXLAN 头中（第 345 行：“The VNI is in an outer header”），用于标识内层以太帧所属租户段。
- VXLAN 头格式与 `I` 标志：第 5 节（第 519–520 行）“Flags (8 bits): where the I flag MUST be set to 1 for a valid VXLAN Network ID (VNI). The other 7 bits (designated ‘R’) are [reserved]”；报文结构图（第 639 行）`|R|R|R|R|I|R|R|R|  Reserved`，`Reserved fields (24 bits and 8 bits): MUST be set to zero on transmission and ignored on receipt`（第 530–531 行）。收端忽略保留字段意味着**抓包不能只靠保留位非零判定畸形攻击，必须先看 `I` 位是否为 1**。
- UDP 端口与源端口熵：第 5 节（第 537–542 行）“IANA has assigned the value 4789 for the VXLAN UDP port, and this value SHOULD be used by default as the destination UDP port. Some early implementations of VXLAN have used other values for the destination port. To enable interoperability ... destination port SHOULD be configurable”；源端口建议取内层报文头哈希以获得 ECMP 负载均衡熵，推荐落在动态/私有端口段 `49152-65535`（第 544–551 行）。
- UDP 校验和规则（第 5 节第 561–573 行）：“It SHOULD be transmitted as zero. When a packet is received with a UDP checksum of zero, it MUST be accepted for decapsulation.” 若发送端携带非零校验和则必须正确计算；解封装端可选择验证非零校验和（失败则丢弃），不验证则接收。**校验和为 0 合法且必须接收，意味着传输层校验和不能作为过滤伪造 VXLAN 报文的依据**。
- 分片约束（第 4/6 节第 484–487 行）：“VTEPs MUST NOT fragment VXLAN packets. Intermediate routers may fragment encapsulated VXLAN packets due to the larger frame size. The destination VTEP MAY silently discard such VXLAN fragments.” 即发送 VTEP 不应主动分片，但 underlay 中间路由器允许把 UDP 分片，而目的 VTEP 被明确允许**静默丢弃分片**——MTU 配置不足或 `df` 标志设置不当会导致部分大包无声消失。

**RFC 7432（BGP MPLS-Based Ethernet VPN，[RFC7432.html](上游原文/文档/RFC7432.html)）与 RFC 9136（[RFC9136.html](上游原文/文档/RFC9136.html)）：**

- AFI/SAFI 与能力通告：RFC 7432 第 7 节（第 704–708 行）“The EVPN NLRI is carried in BGP ... using BGP Multiprotocol Extensions ... with an Address Family Identifier (AFI) of 25 (L2VPN) and a Subsequent Address Family Identifier (SAFI) of 70 (EVPN). The NLRI field in the MP_REACH_NLRI/MP_UNREACH_NLRI attribute contains the EVPN NLRI”；第 710–714 行要求用 MP-BGP 能力通告协商：`capability code 1`（multiprotocol BGP）+ AFI 25 + SAFI 70。会话未协商该 AFI/SAFI 就不会互发 EVPN NLRI。
- NLRI 通用外壳：1 字节 `Route Type` + 1 字节 `Length` + 变长类型体（RFC 9136 第 3 节图示引用 RFC 7432，[RFC9136.html](上游原文/文档/RFC9136.html) 第 1890–1895 行：`Route Type (1 octet)`、`Length (1 octet)`、`Route Type specific (variable)`）。`Length` 字段单位是**字节数（NLRI 类型体长度）**，与 IPv4/IPv6 前缀掩码长度（bit）字段不同。
- RT-5 长度与关键字段（RFC 9136 第 3.1 节）：IPv4 RT-5 “Length field set to 34”（第 1937 行），IPv6 RT-5 “Length field set to 58”（第 1963 行）；第 1991–1994 行原文：“The Length field of the BGP EVPN NLRI for an EVPN IP Prefix route MUST be either 34 (if IPv4 addresses are carried) or 58 (if IPv6 addresses are carried). The IP prefix and gateway IP address MUST be from the same IP address family.” IPv4 结构字段（第 1943–1955 行）：RD(8B)、ESI(10B)、Ethernet Tag ID(4B)、IP Prefix Length(1B，0–32)、IP Prefix(4B)、GW IP Address(4B)、MPLS Label(3B)；IPv6 对应 IP Prefix(16B) 与 GW IP Address(16B)（第 1975–1981 行）。
- RT-5 标签、Overlay Index 与撤回收缩（RFC 9136 第 3.1 节第 2018–2025 行）：MPLS Label 3 字节中高 20 位为标签值；若使用基于 Overlay Index 的递归解析，发送时标签 SHOULD 置零；收到标签为零的路由时“the route MUST contain an Overlay Index ... If the received label is zero and the route does not contain an Overlay Index, it MUST be ‘treat as withdraw’ [RFC7606]”（第 2021–2025 行）。ESI 作为 Overlay Index 时必须非全零 10 字节，否则全零（第 2002–2004 行）；GW IP 不作 Overlay Index 时必须全零（第 2012–2015 行）。第 2033 行说明可携带 `EVPN Router's MAC Extended Community`（用于对端解封装后的源 MAC / 网关 MAC 标识）。

### 2. VTEP 与 VNI 转发模型：数据面学习 vs 控制面学习

- VTEP（VXLAN Tunnel Endpoint）负责内层以太帧与外层 UDP/IP 封装互转。外层源 IP 为本 VTEP 标识地址（通常 loopback），目的 IP 为远端 VTEP 地址或 VXLAN 组播组地址；外层源 UDP 端口按内层哈希提供 ECMP 熵，目的 UDP 端口为 4789（或可配置的早期端口）。VNI 必须在接收 VTEP 本地已配置，否则即使内层 MAC 命中 FDB 也不属于同一二层段（RFC 7348 第 398–402 行描述 VTEP 检查 VNI 有效性及目的 VM MAC 是否归属该 VNI）。
- 两种学习/寻址模型：
  - Flood-and-learn（RFC 7348 数据面模式）：未知单播（Unicast Unknown）、组播与广播（BUM）通过组播组或头端复制（Head-End Replication，向所有远端 VTEP 逐个单播复制）泛洪；VTEP 从收到的 VXLAN 帧记录「内层源 MAC ↔ 外层源 VTEP IP」映射进 FDB。风险：依赖内层源 MAC 信任，若内层源 MAC 被伪造或出现环路，远端 FDB 表项会被错误重指向（MAC flapping）；且大量未知单播/广播流量冲击组播网络。
  - Control-plane learning（EVPN，RFC 7432）：远端可达 MAC（和 IP）通过 BGP RT-2 预先分发到各 VTEP，BUM 转发列表由 RT-3 IMET 路由成员关系建立（详见第 3 节），未知名单播可按 EVPN 规则抑制或按组播成员转发；控制面学习仍依赖 BGP 会话安全与路由过滤，不是独立加密信道。
- 封装开销与 MTU 计算：外层 IPv4 头 20B + 外层 UDP 头 8B + VXLAN 头 8B = 36 字节隧道新增头开销；若从内层 IP 包视角计算（含内层以太头 14B），相对纯 IP 转发增加了 50 字节（内层带 802.1Q 标签再加 4 字节为 54 字节）。当物理 underlay MTU 为 1500 且不允许/不可达端去分片时，内层 1500 字节 IP 报文无法无分片穿过隧道。Linux 手册 [ip-link.8.in](上游原文/iproute2/man/man8/ip-link.8.in) 第 748–757 行说明 `df` 默认 `unset`（“By default, the [DF] bit is not set”），一旦 underlay 对包分片而目的 VTEP 丢弃分片（RFC 7348 第 484–486 行），会出现“小包通、大包断”的静默丢包。

### 3. BGP EVPN 路由类型 RT-1 至 RT-5 拆解

下表按 RFC 7432 第 7.1–7.4 节（[RFC7432.html](上游原文/文档/RFC7432.html) 第 731–845 行）与 RFC 9136 第 3.1 节（[RFC9136.html](上游原文/文档/RFC9136.html) 第 1934–1986 行）逐字段核对；FRR 显示前缀格式与字符串枚举同时对照 [bgp_evpn_vty.c](上游原文/frr/bgpd/bgp_evpn_vty.c) 第 317–322 行及 [bgp_evpn_private.h](上游原文/frr/bgpd/bgp_evpn_private.h) 第 45–50 行。

| 类型 | 名称 / FRR 标签 | 类型体字段（不含 Route Type=1B、Length=1B 头） | 路由键与属性区分（RFC 原文规则） | 核心作用与 FRR 显示格式 |
| --- | --- | --- | --- | --- |
| RT-1（1） | Ethernet Auto-discovery（A-D），`AD` | RD(8B)、ESI(10B)、Eth Tag ID(4B)、MPLS Label(3B)（第 735–742 行） | 第 744–747 行：只有 ESI 和 Eth Tag ID 算 NLRI prefix 一部分，MPLS Label 视为路由属性 | 多归属场景快速收敛与别名/备份路径（ES 级别 per-ES 与 EVI 级别 per-EVI）；FRR 格式 `[1]:[EthTag]:[ESI]:[IPlen]:[VTEP-IP]:[Frag-id]` |
| RT-2（2） | MAC/IP Advertisement，`MACIP` | RD(8B)、ESI(10B)、Eth Tag ID(4B)、MAC Length(1B)、MAC(6B)、IP Length(1B)、IP(0/4/16B)、Label1(3B)、Label2(0或3B)（第 758–775 行） | 第 785–790 行：Eth Tag ID + MAC len + MAC + IP len + IP 构成前缀键；ESI、Label1、Label2 视为属性（Label1 常用于 L2VNI/VNI） | 分发主机 MAC（及可选 IP）可达性；`IP Length` 与 `MAC Length` 单位是 bit（第 790 行）。FRR 格式 `[2]:[EthTag]:[MAClen]:[MAC]:[IPlen]:[IP]` |
| RT-3（3） | Inclusive Multicast Ethernet Tag（IMET），`IMET` | RD(8B)、Eth Tag ID(4B)、IP Address Length(1B，bit)、Originating Router's IP(4B 或 16B)（第 802–810 行） | 第 815–818 行：Eth Tag ID + IP Length + Originating Router IP 为前缀键 | 通告本 PE 对某 Ethernet Tag 的泛洪/BUM 成员身份与组播/头端复制出口 IP（用于构建 BUM 转发列表）。FRR 格式 `[3]:[EthTag]:[IPlen]:[OrigIP]` |
| RT-4（4） | Ethernet Segment Route，`ES` | RD(8B)、ESI(10B)、IP Address Length(1B)、Originating Router's IP(4B 或 16B)（第 847–855 行） | 第 859–861 行：ESI、IP Address Length 与 Originating Router's IP Address 为前缀键（用于 DF Election 指定转发者选举） | 同一多归属 ES 上的 PE 自动发现彼此（all-active / single-active 冗余）；FRR 格式 `[4]:[ESI]:[IPlen]:[OrigIP]` |
| RT-5（5） | IP Prefix Advertisement（RFC 9136），`IP-PREFIX` | RD(8B)、ESI(10B)、Eth Tag ID(4B)、IP Prefix Length(1B)、IP Prefix(4/16B)、GW IP(4/16B)、MPLS Label(3B) | Length MUST=34（IPv4）或 58（IPv6）；零标签无 Overlay Index 时按 `treat as withdraw` 处理 | 跨 EVPN 发布三层 IP 前缀（对称 IRB、外部路由引入），解耦 IP 前缀与单个 MAC/ARP 绑定。FRR 格式 `[5]:[EthTag]:[IPlen]:[IP]` |

字段核对补充：

- RT-2 的 `IP Address Length` 为 0 时表示纯 MAC 路由（MAC-only，`IP(0B)`），非零时 IPv4 为 32、IPv6 为 128（RFC 7432 第 1859–1860 行在 ARP/ND 上下文明确要求 32 或 128）；MAC Length 正常为 48 bit。抓包若看到 IP Length 非 0/32/128 应视为畸形或非标实现（写卡时核对异常行为）。
- `MPLS Label1` 3 字节字段高 20 位装标签：用于 VXLAN 承载时（RFC 8365 / VXLAN-EVPN 封装约定）填的是 24 位 VNI 而非传统 MPLS 标签值；解析线上 EVPN 时不能把 `Label1` 原始 3 字节直接当作 24 位整数 VNI 而不做移位（RFC 9136 第 2018–2019 行明确 3 字节中高 20 位为标签位的说明与 VXLAN VNI 放置存在实现约定差异，VXLAN 下 VNI 对齐方式写卡时按 RFC 8365 与目标实现核对）。FRR `bgp_evpn.h` 第 162 行提供 `bgp_evpn_label2str` 接口专门处理标签/VNI 字符串转换。
- FRR 源码类型映射佐证：[bgp_evpn_private.h](上游原文/frr/bgpd/bgp_evpn_private.h) 第 45–50 行 `bgp_evpn_route_type_str[]` 依次为 `{ BGP_EVPN_AD_ROUTE, "AD" }`、`{ BGP_EVPN_MAC_IP_ROUTE, "MACIP" }`、`{ BGP_EVPN_IMET_ROUTE, "IMET" }`、`{ BGP_EVPN_ES_ROUTE, "ES" }`、`{ BGP_EVPN_IP_PREFIX_ROUTE, "IP-PREFIX" }`；内联构造函数 `build_evpn_type2_prefix`（第 735 行）、`build_type5_prefix_from_ip_prefix`（第 749 行）、`build_evpn_type3_prefix`（第 774 行）、`build_evpn_type4_prefix`（第 788 行，前缀尺寸宏 `BGP_EVPN_TYPE4_V4_PSIZE 23` / `TYPE4_V6_PSIZE 35` 见第 42–43 行）、`build_evpn_type1_prefix`（第 807 行）给出代码级前缀打包顺序。第 56–57 行注释还说明当前 EVI 类型对应 L2 VNI（“every EVI corresponds to a L2 VNI”）。
- 多归属配套扩展团体：ESI Label Extended Community（RFC 7432 §7.5 第 865–871 行）为 transitive 扩展团体，Type=`0x06`、Sub-Type=`0x01`，可随以太 A-D 路由携带，用于多归属站点水平分割（split-horizon）过滤；ES-Import Route Target（§7.6 目录项第 91 行）用于限定同 ES 对端导入 RT-4；Default Gateway Extended Community（§7.8 目录项第 93 行）标记默认网关路由。后两者具体字节 type/subtype 值未逐行摘抄，写卡时核对。

### 4. MAC Mobility 与 ARP/ND 抑制机制（含 RFC 逐句摘录）

- ARP/ND 抑制的收益与前提：RFC 7432 第 10 节（[RFC7432.html](上游原文/文档/RFC7432.html) 第 1840–1858 行）原文说明该选项 “can be used to minimize the flooding of ARP or Neighbor Discovery (ND) messages over the MPLS network and to remote CEs”，同时减少终端处理开销；PE 可在控制面/管理面或侦听 CE 报文学到 MAC 与 IP 的绑定，并 “include it in the MAC/IP Advertisement route”（第 1855–1857 行）。其核心是**用 BGP RT-2 中的 IP 绑定换取对 ARP/ND 广播/组播请求的代答或抑制**，前提是绑定信息准确且及时失效。
- 地址长度与一 IP 一轨则（第 1859–1868 行）：
  - “For ARP and ND purposes, the IP Address Length field MUST be set to 32 for an IPv4 address or 128 for an IPv6 address.”（第 1859–1860 行）
  - 同一 MAC 关联多个 IP（如双栈同时有 IPv4 与 IPv6，第 1864–1866 行明确举例 dual-IP-stack scenario）时，“multiple MAC/IP Advertisement routes MUST be generated, one for each IP address”；某个 IP 解绑时必须只撤销该 IP 对应的 MAC/IP 路由（第 1867–1868 行）。双栈主机因此正常应有两条 RT-2（或一条 MAC-only 加两条 MAC+IP），看到同 MAC 多条 RT-2 本身不是异常。
- MAC-only 与 MAC/IP 解耦（第 1870–1882 行）：数据面 MAC 学习可与 ARP 侦听生成的 MAC/IP 路由独立并存；当 ARP 老化撤销 MAC/IP 路由时，远端 PE 收到 withdraw 后 “MUST delete the corresponding entry from the ARP table but not the MAC entry from the MAC-VRF table, unless it receives a withdraw message for the MAC-only route”（第 1879–1882 行）。误把 MAC/IP 撤销同步清掉 MAC 转发表，会把仍可二层转发的在线主机变成未知单播泛洪源。
- ARP Proxy 行为（第 1884–1886 行）：“When a PE receives an ARP Request for an IP address from a CE, and if the PE has the MAC address binding for that IP address, the PE SHOULD perform ARP proxy by responding to the ARP Request.” 若 PE 的 ARP 缓存被投毒（例如错误 IP↔MAC 绑定经 RT-2 传播或本地 ARP 欺骗被侦听），所有被抑制的请求都会收到错误网关/主机 MAC 的代答——ARP/ND 抑制把广播放大风险转换成了**集中式缓存投毒风险**；默认网关 ARP 应答按第 10.1 节（第 1894–1896 行）由配置默认网关地址的 PE 回复。
- MAC Mobility 扩展团体（RFC 7432 §7.7，第 959–979 行，序列号图示第 968 行）与 §15 序列号规则（第 2496–2559 行）：
  - 序列号用于比较同一 MAC 通告的新旧位置：PE 检测到 MAC 从一个 ESI 移到另一 ESI 时递增序列号重发（第 2496–2512 行规则，“sequence number one greater”）；收到序列号更大的通告优先采纳（第 2525 行附近规则），若收到同序列号但来自不同 ESI 的冲突通告则触发重复地址/MAC 移动检测处理（第 2552–2559 行附近讨论同序列号冲突）。第 973 行注明静态 MAC 时序列号不增长（static MAC 不可移动标志位）。
  - 安全含义：若控制面缺乏路由策略约束，恶意或失陷 VTEP 反复以更高序列号宣告他人 MAC（MAC 抖动劫持）可迫使全网更新 RT-2 下一跳，并反复触发 ARP 缓存刷新与 BUM 流量改道；单纯检查“是否收到 RT-2”无法发现序列号被持续抬高的攻击，需要监控单 MAC 单位时间移动次数和序列号增速。

### 5. L2VNI 与 L3VNI / IRB 关系与 FRR 配置拆解

- L2VNI 与 L3VNI：L2VNI 映射桥接域（Broadcast Domain / EVI，L2 子接口或桥域），对应 RT-1/2/3/4 的以太标签/桥域上下文；跨子网转发需要三层 VRF，L3VNI（或三层 VXLAN 接口）把 VRF 的 IP 路由放进 VXLAN 隧道，与 RT-5 IP Prefix 路由配合实现对称 IRB（RFC 9135《Integrated Routing and Bridging in EVPN》，[RFC9135.html](上游原文/文档/RFC9135.html)）。FRR 在代码中区分 L2VNI 与 L3VNI 的路由目标列表和查看入口（`bgp_evpn_vty.c` 第 3706 行注释 `Zebra replays the L3VNIs on the next advertise-all-vni`，第 3840 行配置回显 ` advertise-default-gw`，以及 EVPN VRF/L2VNI import RT 展示函数族）。

FRR 源码核实的 EVPN 命令与开关（[bgp_evpn_vty.c](上游原文/frr/bgpd/bgp_evpn_vty.c)）：

- 全局 EVPN 开关条件宏：`bgp_evpn.h` 第 15 行 `#define EVPN_ENABLED(bgp) (bgp)->advertise_all_vni` —— 在 FRR 中开启 EVPN 宣告的关键开关就是 `advertise-all-vni`（命令定义在 `bgp_evpn_vty.c` 第 4007 行，字符串 `"advertise-all-vni"` / `"Advertise All local VNIs"`，安装于 `BGP_EVPN_NODE`，即 `address-family l2vpn evpn` 视图下）。
- 网关与 type-5 相关开关：`advertise-default-gw`（第 3936 行，描述 `Advertise default g/w mac-ip routes in EVPN for a VNI`，第 3937 行；另有 `no advertise-default-gw` 第 3952 行）、`advertise gateway IP overlay index` 说明行（第 4441 行）；type-5 前缀通告命令定义为 `"advertise " BGP_AFI_CMD_STR "" BGP_SAFI_CMD_STR`（第 4433–4436 行，可选 `[gateway-ip] [route-map RMAP_NAME] [skip-evpn-imported] [reoriginate]`）。
- RD 与 RT：L2VNI RD 命令含 `"rd ASN:NN_OR_IP-ADDRESS:NN"`（第 6893 行）；`route-target  RTLIST...`（第 7598、8033 行）。第 7730 行打印弃用提示 `%% "route-target %s auto" is deprecated, use "auto-route-target %s add-always"\n` —— 旧式 `route-target ... auto` 在新版本 FRR 已标记弃用，配置比对脚本若只搜 `route-target auto` 会漏掉新写法或误报配置缺失。
- BUM 泛洪控制（源码字面字符串已核对）：`[no] flooding <disable|head-end-replication>`（`DEFPY(bgp_evpn_flood_control, ...)`，字符串 `"[no$no] flooding <disable$disable|head-end-replication$her>"`，说明为 `Specify handling for BUM packets`）——在 L2VNI 全局或 per-VNI 视图（`BGP_EVPN_VNI_NODE`）配置 BUM 处理方式：`disable` 关闭泛洪，`head-end-replication`（`her`）使用头端复制替代 underlay 组播。注意 `flooding disable` 若未配齐远端成员发现会导致合法 BUM 流量不可达。
- 只读查看命令（直接从 `DEFUN`/`DEFPY` 定义行摘录）：
  - `show [ip] bgp l2vpn evpn`（`DEFUN` 第 1371 行起，`show_ip_bgp_l2vpn_evpn`）
  - `show [ip] bgp l2vpn evpn rd <ASN:NN_OR_IP-ADDRESS:NN|all>`（第 1380–1382 行，`show_ip_bgp_l2vpn_evpn_rd`）
  - `show [ip] bgp l2vpn evpn rd <...> neighbors <A.B.C.D|X:X::X:X|WORD> routes [json]`（第 1459–1461 行）
  - `show bgp l2vpn evpn vni [<VNI范围>] [json]`（`DEFPY` 第 5131–5133 行，前缀中不带 `[ip]`）

```frr
! FRR BGP EVPN 配置结构示意（关键字均来自 bgp_evpn_vty.c 归档源码字面字符串；非完整生产配置）
router bgp <ASN>
 bgp router-id <ROUTER_ID_IP>
 neighbor <RR_OR_PEER_IP> remote-as <ASN>
 !
 address-family l2vpn evpn
  neighbor <RR_OR_PEER_IP> activate
  advertise-all-vni
  advertise-default-gw
 exit-address-family
!
! L2VNI / VRF 上下文（VNI 视图下 RD/RT 字面格式来自第 6893、7598 行与 VNI 节点安装表）
! rd <RD_ASN:NN>
! route-target both <RT_ASN:NN>
! flooding head-end-replication
```

条件：仅在离线文本审阅、自备 FRR 实验室或授权测试设备的候选配置审查中使用；`<ASN>`、`<ROUTER_ID_IP>`、`<RR_OR_PEER_IP>`、`<RD_ASN:NN>`、`<RT_ASN:NN>` 均为占位符，不得填入真实运营商或第三方 AS 标识做外发测试。
检测/噪声：开启 `advertise-all-vni` 会立刻向已激活 `l2vpn evpn` 邻居发布本地全部 VNI 对应的 IMET/RT 路由；若 RT 过滤策略缺失，会把本端租户 MAC/ARP 路由泄露给不应导入的邻居或把对端路由误导入本地桥域。

Linux 数据面 VXLAN 接口参数拆解（[ip-link.8.in](上游原文/iproute2/man/man8/ip-link.8.in) 第 649–791 行）：

- `id VNI`（第 713–715 行）指定 24 位 VNI；`dev PHYS_DEV`（第 717–718 行）指定底层物理出接口。
- `group IPADDR` 与 `remote IPADDR` **互斥**（第 721–733 行）：`group` 加入组播组（组播泛洪模型）；`remote` 是 FDB 中查不到目的链路层地址时使用的单播目的 IP（单播头端复制/静态远端模型，两个方向到对端 VTEP 时需配套 FDB `dst` 条目，纯 `remote` 语义以手册第 729–730 行为准）。
- `local IPADDR` 指定源 IP（第 736–737 行）；`ttl`/`tos` 设置外层 TTL/TOS（第 740–745 行）；`df` 默认不设 DF 位（第 748–757 行）；`dstport PORT` 显式指定目的 UDP 端口（第 764–766 行——**建议显式写 4789**，不要依赖隐式默认值；Scapy 的 `VXLAN` 类默认把 `UDP.dport` 覆写为 `8472`，见 [vxlan.py](上游原文/scapy/scapy/layers/vxlan.py) 第 64–67 行 `# Use default linux implementation port` / `overload_fields = { UDP: {'dport': 8472} }`，与 RFC 7348 默认 4789 不同，是测试脚本常见踩坑点）。
- 源端口与保留位：`srcport MIN MAX`（第 769–771 行）限定源 UDP 端口范围；`reserved_bits VALUE`（第 774–779 行）按位掩码控制允许哪些 VXLAN 头保留位非零——手册说明内核默认拒绝不期望的保留位（第 776–779 行）。对接不支持新特性的对端时保留位过宽会掩盖异常报文，过窄又会丢弃 VXLAN-GPE/GBP 合法扩展（Scapy `VXLAN` 第 32–59 行包含 `NextProtocol`、`gpid`/`gpflags` 条件分支字段，说明 VXLAN-GPE/GBP 头布局与基础 RFC 7348 保留位含义不同）。
- 学习开关：`[no] learning`（第 781–783 行）控制是否从入向报文向 FDB 写入动态表项（配合 EVPN 控制面学习时关闭数据面动态学习可防止未经 BGP 验证的内层源 MAC 改写 FDB）；`[no] proxy`（第 790–791 行）只表示 `ARP proxy is turned on` 的内核 VXLAN 设备开关——**这是 Linux 数据面本地 ARP proxy，与 RFC 7432 第 10 节由 BGP RT-2 分发支撑的 EVPN PE ARP proxy 不是同一个开关**，单独开 `proxy` 而 FDB 无远端 MAC 条目时照样代答失败或泛洪。
- 选项区分：`[no] external` 与 `[no] vnifilter`（第 700–706 行）——`external`/`vnifilter` 用于外部控制器按 VNI 管理/过滤模式的接口形态（具体内核语义随版本变化，写卡时核对目标内核手册），不应当作通用安全开关盲开。

```sh
# Linux VXLAN 接口与只读核查命令结构示意（参数名来自 ip-link.8.in；示例使用文档网段与占位符）
ip link add name <VXLAN_IF> type vxlan id <VNI_24BIT> dev <PHYS_IF> local 192.0.2.11 remote 192.0.2.12 dstport 4789 nolearning
ip -d link show type vxlan
bridge fdb show dev <VXLAN_IF>
```

条件：只在隔离实验环境或离线语法核对时使用；`nolearning` 关闭数据面 FDB 自学习后若未由 BGP EVPN/控制器下发 FDB 条目，远端单播将依赖 `remote` 默认出口或泛洪，务必先在实验拓扑确认转发表。
检测/噪声：`ip link add` 与参数修改属于写操作，会改变网络命名空间接口配置；本页仅给出结构示意，实际验证仅限自备隔离环境。抓包侧注意 Scapy 默认 `dport=8472` 与 RFC 默认 `4789` 的差异，抓包过滤应显式写成 `udp port 4789 or udp port 8472` 并核对设备实际 `dstport`。

### 6. VXLAN/EVPN 伪造与泄露面（防守视角归纳）

- VXLAN 数据面无源验证：外层 UDP 4789 明文承载内层以太帧，RFC 7348 无 VTEP 身份认证、无完整性签名且 UDP 校验和可为 0（第 561–562 行）。任何能路由到达 VTEP 4789/udp 的主机若能猜到/得知有效 VNI（24 位且常在控制面公开传输），即可构造合法 `I` 位 VXLAN 包打入桥域；在开启 `learning` 的 VTEP 上还可投毒「内层源 MAC → 攻击者外层 VTEP IP」FDB 映射。
- BGP EVPN 路由层面的风险：BGP 邻居认证（TCP MD5 / TCP-AO）保护的是会话通道，不验证 RT/VNI 业务归属合理性；RPKI ROV（见 [BGP机制与劫持复现边界](../路由协议安全/BGP机制与劫持复现边界.md)）校验的是 IP 单播前缀起源 AS，**不校验 EVPN AFI 25/SAFI 70 的 MAC/IP/RT-5 路由**。错误或过宽的 Route Target 导入导出（或 RT 列表重叠）会造成跨租户 MAC/IP/前缀串段；伪造 RT-2 可劫持同 EVI 内任意主机的二层流量，伪造 RT-5 或 Overlay Index（GW IP/ESI 组合）可劫持三层前缀到错误 VTEP。
- ARP/ND 抑制被滥用：攻击者若能在被侦听链路上伪造某 IP 的 ARP Reply 让本端 VTEP 学到假绑定，再经 RT-2 传播至全网，其他 VTEP 的 ARP Proxy 会稳定地把受害者 IP 代答为攻击者 MAC；反之若 RT-2 被批量撤销，依赖 ARP Proxy 抑制的租户会瞬间把请求打回泛洪通道形成 ARP 广播风暴。
- 控制面依赖与 MTU 静默黑洞：FDB 控制面下发依赖 BGP 会话稳定与 zebra 同步（FRR `bgp_evpn_local_macip_add` 第 8734 行、`bgp_evpn_local_vni_add` 第 9283 行说明本地 MAC/VNI 增删与 BGP 表交互）；`df` 默认不设位 + underlay 分片 + 目的 VTEP 丢弃分片（RFC 7348 第 484–486 行）形成难排查的大包丢包黑洞。

## 检测观测与核对清单

- 控制面与抓包信号：
  - 外层 VXLAN：非 VTEP 资产清单内的源 IP 向本 VTEP 发 UDP 4789（或自定义 `dstport`）流量；VXLAN 头 `I` 位为 0 却仍发往生产 VXLAN 端口；VNI 不在本网关/本租户允许 VNI 集合内（VNI 越界）；同一源 VTEP 的 UDP 源端口完全固定不变（可能是静态伪造工具，正常内层哈希应有分布；但单内层五元组长流也可能端口稳定，需结合多流判断）。
  - BGP EVPN NLRI：未协商 AFI 25/SAFI 70 能力却收到相关 MP_REACH_NLRI；RT-2 `IP Address Length` 非 0/32/128；RT-5 `Length` 非 34 或 58（RFC 9136 第 1992 行）；RT-5 标签为 0 且无 GW IP / ESI / EVPN Router's MAC Overlay Index 却未按预期被 `treat as withdraw`（RFC 9136 第 2021–2025 行，对端异常容错核查）；GW IP 与 IP Prefix 地址族不一致（违反 RFC 9136 第 1993–1994 行）；非多归属业务 EVI 中出现非零 ESI。
  - MAC 移动与 ARP 抑制：同一 `{Eth Tag/VNI, MAC}` 在短时间窗内出现在多个不同远端 VTEP IP 的 RT-2 中（MAC 抖动），MAC Mobility 扩展团体 `sequence` 快速单调递增；同一 IP 对应多个 MAC（双 IP 不同接口除外，如网关任播——需按资产类型排除）；ARP Proxy 开启后本地 ARP 广播量骤降但目的不可达比例上升（抑制生效但缓存异常）；单 MAC 收到高频免费 ARP/NA 或 RT-2 撤销重发。
  - FDB/隧道表项一致性：EVPN RT-2 学到的 MAC 对应远端 VTEP IP 与 VXLAN FDB `dst` 项不一致；`learning` 开启时本地 VXLAN FDB 动态项与 BGP EVPN 表项长期冲突。
- 日志与指标字段：
  - FRR / BGP 字段（展示格式参考 `bgp_evpn_vty.c` 第 317–322 行）：`afi=25`、`safi=70`、`route_type`（1–5）或 FRR 类型标签（`AD`/`MACIP`/`IMET`/`ES`/`IP-PREFIX`）、`rd`、`eth_tag`、`esi`、`mac`、`ip`、`vni`/`label`、`vtep_ip`/`nexthop`、`ext_community.rt`、`mac_mobility_seq`、`json` 输出中的路由条目键。配置侧字段：`advertise_all_vni`（`bgp_evpn.h` 第 15 行）、`advertise_default_gw`、`flooding`（`disable`/`head-end-replication`）、RD/RT 列表。
  - Linux VXLAN 字段：`ip -d link show type vxlan` 输出的 `id`、`local`、`remote`/`group`、`dstport`、`srcport`、`df`、`learning`、`proxy`、`ttl`、`tos`；`bridge fdb show` 中的 MAC、`dev`、`dst`（远端 VTEP IP）、`vlan`/`self`/`master` 标志。
  - 流量指标：UDP 4789 流量速率与包长分布、IP 分片标志 MF/Fragment Offset 非零的包量、ICMP 不可达（Fragmentation needed）报错数、BUM 泛洪包占比。
- 误报边界：
  - 虚拟机热迁移、容器 Pod 重建/漂移、负载均衡 HA 切换会触发合法 MAC Mobility 序列号递增与 RT-2 撤销更新；按云平台迁移事件与 CMDB 主机迁移记录关联排除。
  - 双栈主机同一 MAC 有两条不同 IP 的 RT-2（IPv4 + IPv6 各一条）完全符合 RFC 7432 第 1862–1866 行规则，不是重复路由。
  - Scapy 脚本默认 UDP 8472、厂商早期设备自定义端口（RFC 7348 第 539–542 行允许 `dstport` 配置）会造成“非 4789 端口 VXLAN”误报；先核对端口台账。
  - underlay 路由 ECMP 路径切换会让同一对 VTEP 的外层 IP/UDP 报文走不同物理链路，在单链路镜像上看像流量中断或乱序，需看端到端收敛指标。
  - VXLAN 硬件卸载（内核或网卡 offloads）会让宿主机上抓包看不到外层 VXLAN 头或看到未剥离的封装头；抓包位置选择在解封装前后对比，不能仅凭宿主机接口看到内层 MAC 就断定未封装。
- 关联阅读：[VLAN与STP保护机制](VLAN与STP保护机制.md)（底层 VLAN 隔离与二层控制面根因）、[MPLS_SRv6与链路发现协议](MPLS_SRv6与链路发现协议.md)（MPLS 标签承载与 SRv6 传输底座）、[BGP机制与劫持复现边界](../路由协议安全/BGP机制与劫持复现边界.md)（BGP 会话安全、TCP-AO 与路由劫持边界）、[网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 来源与许可

- 来源：IETF RFC 7348（VXLAN，https://www.rfc-editor.org/rfc/rfc7348.html ）、RFC 7432（BGP MPLS-Based Ethernet VPN，https://www.rfc-editor.org/rfc/rfc7432.html ）、RFC 9136（IP Prefix Advertisement in EVPN，https://www.rfc-editor.org/rfc/rfc9136.html ）、RFC 9135（Integrated Routing and Bridging in EVPN，https://www.rfc-editor.org/rfc/rfc9135.html ），2026-12-24 取得，许可见各文档版权条款（IETF Trust / Independent Submission 对应条款）；HTML 快照见 `上游原文/文档/`（链接：[RFC7348.html](上游原文/文档/RFC7348.html)、[RFC7432.html](上游原文/文档/RFC7432.html)、[RFC9136.html](上游原文/文档/RFC9136.html)、[RFC9135.html](上游原文/文档/RFC9135.html)）。**独立归档，不并入自写 MIT 内容**。
- 来源：FRRouting/frr（https://github.com/FRRouting/frr ），固定提交 `a006dd4aba4aa0906b374b1a4626f8184553659f`，2026-12-24 取得，文件 SPDX 为 `GPL-2.0-or-later`（许可全文 [上游原文/frr/doc/licenses/GPL-2.0](上游原文/frr/doc/licenses/GPL-2.0)，项目说明 [上游原文/frr/COPYING](上游原文/frr/COPYING)）；**独立归档，不并入自写 MIT 内容**。
- 来源：iproute2（https://github.com/iproute2/iproute2 ），固定 tag `v7.4.0`、提交 `dd6815bf8b7754c2199c7fd40186f7daa7ebbd2c`，2026-12-24 取得，GNU GPL v2（[上游原文/iproute2/COPYING](上游原文/iproute2/COPYING)）；**独立归档，不并入自写 MIT 内容**。
- 来源：secdev/scapy（https://github.com/secdev/scapy ），固定提交 `2c5f2d326c8be8ec1923be3143c378dc91057c67`，2026-12-24 取得，GNU GPL v2（[上游原文/scapy/LICENSE](上游原文/scapy/LICENSE)）；**独立归档，不并入自写 MIT 内容**。
- 完整文件说明与 SHA-256 校验值见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：RFC 与源码仅用于静态机制核对与检测字段设计；RFC 7348 本身为 Informational，RFC 8365（EVPN 在 VXLAN 封装下的标签/VNI 映射细则）与扩展团体完整字节 type/subtype 未归档，相应二进制细节已在正文标注写卡时核对；示例配置未在任何设备下发，不包含真实 AS/VNI/凭据。
- 证据状态：文档核对。
