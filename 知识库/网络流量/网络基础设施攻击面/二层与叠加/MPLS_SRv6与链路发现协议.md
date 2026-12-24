# MPLS、SRv6 与链路发现协议机制（R-DEEP-112）

范围：对照 RFC 3031/3032 与 RFC 5036 拆解 MPLS 标签栈、特殊标签、PHP 与 LDP 发现/会话/消息/TLV；对照 RFC 8986 与 RFC 8754 拆解 SRv6 SID 结构和 SRH 报文格式、指针更新与信任域边界；对照 Open vSwitch `lacp.c`、Scapy 与 Linux bonding 文档拆解 LACP（802.1AX），对照 lldpd 与 Scapy 拆解 LLDP（802.1AB）/CDP 字段；统一给出抓包字段偏移与伪造面分析。

安全边界：本页用于自有或授权网络的协议字段理解、抓包分析和配置核查；不得向生产链路注入伪造 LDP Label Mapping、伪造 SRH、伪造 LACPDU 或伪造 LLDP/CDP 报文以劫持转发路径或欺骗运维拓扑。所有示例地址仅使用回环、私网或文档网段（`192.0.2.0/24`、`2001:db8::/32` 等），给出的十六进制字节序列均标注为「字段拆解构造示意」，非实测抓包输出。

## 机制与材料拆解

### 1. MPLS 标签栈与特殊标签（RFC 3031 / RFC 3032）

- 4 字节标签栈项编码：[RFC3032.html](上游原文/文档/RFC3032.html) 第 2.1 节（第 142–155 行）规定每个标签栈项 4 字节，位域为：
  - `Label`：20 位标签值（第 152 行；有效标签范围 0–1048575，低位标签保留见下文）。
  - `Exp`：3 位（RFC 3032 写作 Experimental Use，第 153 行；后续 QoS/TC 语义由此字段承载，Scapy 字段名就叫 `cos`）。
  - `S`（Bottom of Stack）：1 位，“set to one for the last entry in the label stack (i.e., for the bottom of the stack), and zero for all other label stack entries”（第 179–181 行）。
  - `TTL`：8 位生存时间（第 155、183–186 行）。
  - 顺序与位置（第 169–173 行）：“The label stack entries appear AFTER the data link layer headers, but BEFORE any network layer headers. The top of the label stack appears earliest in the packet ... The network layer packet immediately follows the label stack entry which has the S bit set.”
- 以太网封装类型（RFC 3032 第 4 节附近，第 986–997 行）：位于数据链路层头（包括可能存在的 802.1Q VLAN 标签）之后；`0x8847` 表示 MPLS 单播帧（第 989–990 行 “The ethertype value 8847 hex is used to indicate that a frame is carrying an MPLS unicast packet”），`0x8848` 表示 MPLS 组播帧（第 992–993 行）。**抓包过滤只写 `ether proto 0x8847` 会漏掉带 802.1Q 外层标签后再跟 MPLS EtherType 的帧，或把 `0x8848` 组播漏掉；同时 BGP/MPLS VPN 等还可能在 MPLS 标签后用首字节 nibble（4=IPv4、6=IPv6）或伪线控制字（CW）区分载荷**。
- Scapy 字段模型与载荷推断（[mpls.py](上游原文/scapy/scapy/contrib/mpls.py)）：
  - `MPLS` 类（第 41–46 行）：`BitField("label", 3, 20)`、`BitField("cos", 0, 3)`、`BitField("s", 1, 1)`、`ByteField("ttl", 0)`。
  - `guess_payload_class`（第 48–61 行）：`if not self.s: return MPLS`（栈未到底继续按 `MPLS` 解析）；到底后读取下一字节高 4 位 nibble，`4` → `IP`、`6` → `IPv6`、`5` → `BIER`（第 52–58 行），否则若前两字节为 0 则走 `EoMCW`（第 35–39 行伪线控制字分支），其余回退 `Ether`（第 60 行附近）。说明**解析器靠 S 位切栈、靠下一字节高 4 位猜三层协议**；非标准 CW 或首字节被构造时，Scapy 解析出的上层类型可能偏离真实业务。
- 标签操作与 Implicit NULL（PHP，倒数第二跳弹出）：RFC 3031 定义 label swap/push/pop 的基本语义（§3.13 Label Swapping，目录第 58 行）与 §4.1.5 Implicit NULL（[RFC3031.html](上游原文/文档/RFC3031.html) 第 2189–2197 行）：“If ... Rd has distributed a binding of Implicit NULL to the corresponding address prefix, then instead of replacing the value of the label on top of the label stack, Ru pops the label stack, and then forwards the resulting packet to Rd.” 即在倒数第二跳 LSR（Ru）弹出顶层标签，把裸 IP 包交给出口 LSR（Rd），减轻出口双查标签+IP 负担。
- 特殊用途标签保留值（RFC 3032 §2.1 第 225–263 行逐条原文核对）：
  - `0`：IPv4 Explicit NULL Label——只能位于标签栈底（合法位置仅限栈底），转发行为为弹出整个标签栈后按 IPv4 头转发（第 227–231 行）。它会真实出现在线上封装里，要求出站路由器继续做 IPv4 转发/ QoS 处理。
  - `1`：Router Alert Label——“legal anywhere in the label stack except at the bottom”（第 233–235 行，可在任意位置但**不得位于栈底**）；位于栈顶时交付本地软件模块处理，实际转发由下方标签决定，继续转发前会把 Router Alert 标签压回栈顶（第 235–244 行）。线上出现标签值 1 且 S=1 即为位置非法。
  - `2`：IPv6 Explicit NULL Label——只能位于栈底，弹出栈后按 IPv6 头转发（第 247–251 行）。
  - `3`：Implicit NULL Label——“never actually appears in the encapsulation”（第 253–261 行）：只用于 LDP 等分发协议宣告，若在真实线上数据包的标签字段抓到 `label=3`（非 LDP 报文），属于违规实现或异常构造报文。
  - `4–15`：保留（第 263 行 “Values 4-15 are reserved”）。
- 标签安全面与失效边界：
  - MPLS 标签交换本身**不加密、不认证**；标签只在 LSR 本地入标签接口/标签空间（ILM）内有意义（RFC 3031 §3.14 Scope and Uniqueness of Labels，目录第 59 行；§3.18 Invalid Incoming Labels，目录第 63 行）。若攻击者能在 LSR 接口上发出带任意标签的 `0x8847` 帧，且该标签在本地 ILM 表中有绑定，LSR 会按标签直接交换转发，绕过基于目的 IP 的边界 ACL（标签嵌套越深，底层过滤越难看见内层 IP）。
  - TTL 与环路：标签交换依赖标签栈 TTL 防环（RFC 3031 §3.23 Time-to-Live，目录第 68 行；RFC 3032 §2.4 处理规则）。内层 IP TTL 与标签 TTL 的映射（pipe/uniform 模式差异）影响路径追踪可见性，检测上不能假定 traceroute 一定看到所有 LSR。
  - 违规标签观测重点：标签 `3` 出现在数据平面、`label=1` 位于 `S=1`、标签 `0` 未按栈底语义处理、未在标签分发表分配区间内的高位标签突现（具体默认标签分配下界 16 等为平台惯例，RFC 3031 架构文本未统一规定单一静态起点，设备分配区间写卡时核对）。

### 2. LDP（RFC 5036）：发现、会话、报文与 Label Mapping

- 发现机制（RFC 5036 §2.1/2.3，[RFC5036.html](上游原文/文档/RFC5036.html)）：
  - Link Hellos 用 UDP 发往已知 LDP 发现端口：“LDP Link Hellos are sent as UDP packets addressed to the well-known LDP discovery port for the ‘all routers on this subnet’ group multicast address”（第 583–586 行；子网内所有路由器组播地址即 `224.0.0.2`，对应路由组播语义）。UDP Hello 端口固定为 646：第 4659 行 “The UDP port for LDP Hello messages is 646.”
  - 除 UDP 发现外全部走 TCP 会话：第 321–323 行 “LDP uses the TCP transport ... for everything but the UDP-based discovery mechanism”，第 4661 行 “The TCP port for establishing LDP session connections is 646”。目标发现（Targeted Hello，单播目的地址）允许跨直连网段建立目标 LDP 会话（第 617 行附近）。
- 身份标识与 PDU/消息结构：
  - `LDP Identifier` 为 6 字节（第 485–493 行）：“a six octet quantity used to identify an LSR label space”；前 4 字节为 LSR ID（通常取路由器稳定标识 IP），后 2 字节为 label space 标识，全平台统一标签空间时后 2 字节为 0，接口独立标签空间时非零（第 510–513 行）。
  - PDU 头（图示第 1650–1652 行）：`Version(2B) | PDU Length(2B)` + `LDP Identifier(6B)`，后面接 1 个或多个 LDP Message。
  - 消息头（第 2436–2444 行图示）：`|U| Message Type | Message Length |`（4 字节，首字节最高位为 U，后 15 位为 Message Type）后接 `Message ID`（4 字节，第 2443 行）与 Mandatory/Optional Parameters。
  - 两类 U 位不要混淆（RFC 5036 不同小节分别定义）：
    - 消息头 `U-bit`（Unknown message bit，第 2465–2468 行）：收到未知消息时，`U=0` 向来源返回 Notification，`U=1` 静默忽略该未知消息。
    - TLV 头 `U-bit` 与 `F-bit`（第 1750–1766 行）：TLV 头也有 2 字节（`U|F| Type` 15 位 + `Length` 16 位）。收到未知 TLV 时，若 `U=0` 必须向消息发送方返回 Notification 并**忽略整条消息**；若 `U=1` 则静默忽略该 TLV 并继续处理消息其余部分。`F-bit` 仅在 `U=1` 且消息需被转发时生效：`F=0` 不随消息转发该未知 TLV，`F=1` 原样转发。原文第 1765–1766 行指出设置 U=1、F=1 可让 TLV 作为不透明数据穿过不识别的节点传播——**这既是扩展机制，也可被滥用夹带未解析私有 TLV 穿透边界设备**。
- 已核实的消息类型与常用 TLV 值（全部来自 RFC 5036 归档 HTML 图示行号）：
  - 消息类型：`Notification (0x0001)`（第 2582 行）、`Hello (0x0100)`（第 2824 行）、`Initialization (0x0200)`（第 3030 行）、`KeepAlive (0x0201)`（第 3498 行）、`Address (0x0300)`（第 3542 行）、`Address Withdraw (0x0301)`（第 3613 行）、`Label Mapping (0x0400)`（第 3659 行）、`Label Request (0x0401)`（第 3875 行）、`Label Withdraw (0x0402)`（第 4150 行）、`Label Release (0x0403)`（第 4231 行）、`Label Abort Request (0x0404)`（第 4011 行）。注意 `Hello` 的 TLV `Common Hello Parms` 是 `0x0400`（第 2843 行），与 Label Mapping 消息类型码 `0x0400` 数值相同但**命名空间不同（TLV Type vs Message Type）**——写解析器时严禁混用两个枚举表。
  - 常用 TLV：`FEC (0x0100)`（第 1854 行）、`Generic Label (0x0200)`（第 1970 行）、`ATM Label (0x0201)` / `Frame Relay Label (0x0202)`、`Address List (0x0101)`（第 2105 行）、`Hop Count (0x0103)`（第 2154 行）、`Path Vector (0x0104)`（第 2254 行）、`Status (0x0300)`（第 2363 行，Status TLV 的 U/F 位影响通知传递）、`Common Sess Parms (0x0500)`（第 3051 行）。
  - 会话保活协商：Initialization 里的 `KeepAlive Time` 由双方协商，第 3070–3072 行规定 “The receiving LSR MUST calculate the value of the KeepAlive Timer by using the smaller of its proposed KeepAlive Time and the KeepAlive Time received in the PDU”；KeepAlive 定时器超时是致命错误（“Session KeepAlive Timer Expiration ... fatal error”，第 2763–2765 行）。
- Label Mapping 流程与伪造面：Label Mapping 消息携带 FEC TLV（目的前缀/地址族）与一个或多个标签 TLV（如 Generic Label），向对端 LSR 绑定「某 FEC 对应本端入标签」。若边界路由器与不可信邻居建立了 LDP 会话且未做标签/FEC 绑定过滤，攻击者可以通过宣告特定 FEC 的标签映射改变标签转发关系，将本应到达受保护网段（如 MPLS VPN 内网前缀）的流量重定向至自身 LSP（黑洞或中间人），或通过虚假 FEC 映射消耗 LSR 标签表资源。
- LDP 认证与局限（§2.9 第 1481–1488 行）：RFC 5036 要求支持可配置的 TCP MD5 Signature Option（RFC 2385）机制（“The use of this mechanism MUST be supported as a configurable option”，第 1481–1482 行，基于 RFC 2385 第 1484–1485 行）。局限有两点：其一它只保护 **TCP 646 会话流**，**不保护 UDP 646 Link Hello 发现报文**——伪造 UDP Hello 仍可制造发现邻接或触发会话重协商；其二 MD5 属于老旧算法且无抗重放时间戳，新一代替代是 TCP-AO（同库已归档的 [RFC5925.html](../路由协议安全/上游原文/文档/RFC5925.html)，在 BGP 场景见 [BGP机制与劫持复现边界](../路由协议安全/BGP机制与劫持复现边界.md)，LDP 侧是否支持 TCP-AO 以设备手册写卡时核对）。

### 3. SRv6 SID 与 SRH（RFC 8986 / RFC 8754）

- SID 三段式结构（RFC 8986 §3.1，[RFC8986.html](上游原文/文档/RFC8986.html) 第 1664–1676 行）：SID 是一个 128 位 IPv6 地址，其中 Locator（LOC）编码在 L 个最高有效位，随后是 F 位 Function（FUNCT）与 A 位 Arguments（ARG）（第 1664–1666 行）。Locator 可按 IPv6 基础设施地址块方式分配，文本表示如 `B:N`（Block 与 Node 形式，第 1670 行）。Function 由该节点本地定义含义（第 1491–1492、1573–1575 行：“The function part of the SID is an opaque identification of a local [behavior/function]”）——**同一 128 位地址对不知道其 F 长度和行为表的外部观察者只是一段 IPv6 地址，偏移错误就会把 Arguments 当成 Function 解析**。
- 常见本地行为（RFC 8986 第 4 章目录行号核对）：
  - `End`（Endpoint，基础端点行为，第 4.1 节）与 `End.X`（L3 Cross-Connect，第 4.2 节目录第 1341 行）；
  - 解封装类：`End.DX6`（Decapsulation and IPv6 Cross-Connect，第 1347 行）、`End.DX4`（第 1350 行）、`End.DT6`（Decapsulation and Specific IPv6 Table Lookup，第 1353 行，解封装后查指定 IPv6 VRF 表）、`End.DT4`（第 1356 行，指定 IPv4 表）、`End.DT46`（第 1359 行，IP 双栈表）——DT 系列决定了解封装后进入哪个 VRF/路由表，伪造或错配 `End.DT*` SID 会导致租户 VRF 串线；
  - 二层交叉连接：`End.DX2`（Decapsulation and L2 Cross-Connect，第 1362 行）、`End.DX2V`（VLAN L2 Table Lookup，第 1365 行）；
  - 头端与封装行为：`H.Encaps`（SR Headend with Encapsulation in an SR Policy，第 5.1 节目录第 1402 行）、`End.B6.Encaps`（第 1377 行附近）；
  - 尾节点弹出风味（Flavors）：PSP（Penultimate Segment Pop of the SRH，倒数第二段弹 SRH，第 1386 行）、USP（Ultimate Segment Pop of the SRH，末段弹 SRH，第 1389 行）——启用 PSP/USP 后线上抓包可能在倒数第二跳或终点前看到 SRH 已不存在，属于正常行为而非 SRH 被删除篡改。
- SRH 格式（RFC 8754 §2，Routing Type 4，[RFC8754.html](上游原文/文档/RFC8754.html)）：
  - Routing Type 值固定为 `4`（字段定义第 1469–1470 行 “Routing Type: 4.”，IANA 注册第 2710–2711 行 `4 | Segment Routing Header (SRH)`）。IPv6 Routing Header 的 Next Header 协议号为 `43`（IPv6 路由头标准协议号；Scapy `inet6.py` 第 1131 行 `overload_fields = {IPv6: {"nh": 43}}` 将其挂到 IPv6 之后）。SRH 本身 `Next Header` 字段（偏移 0）表示下一个承载头类型（例如 `4`=IPv4、`41`=IPv6 隧道内层、`17`=UDP、`58`=ICMPv6、`59`=No Next Header；Scapy 默认 `ByteEnumField("nh", 59, ipv6nh)`，见 [inet6.py](上游原文/scapy/scapy/layers/inet6.py) 第 1111 行）。
  - 报文布局（第 1435–1451 行图示）：`Next Header(1B) | Hdr Ext Len(1B) | Routing Type(1B) | Segments Left(1B)` 后接 `Last Entry(1B) | Flags(1B) | Tag(2B)`，再接 `Segment List[0] ... Segment List[n]`（每项 16 字节 IPv6 地址，第 1440/1451 行）和可选 TLV。
  - `Hdr Ext Len` 单位遵循 RFC 8200 §4.4（第 1466–1467 行引用），即以 8 字节为单位且**不含**起始 8 字节。RFC 8754 伪代码用 `max_last_entry = ( Hdr Ext Len / 2 ) - 1`（第 2081 行）反推地址槽数，证明 `Hdr Ext Len = 2*(n+1)` 当无 TLV 时（固定 8B + `(n+1)*16B` 地址共 `(n+1)*16` 字节，折成 8B 单位去掉首 8B 后正好是 `2*(n+1)`）；含 TLV 时需保持 8 字节对齐填充（Scapy 第 1137–1138 行 `# The extension must be align on 8 bytes` 及其 TLV 长度公式 `8 * pkt.len - 16 * (pkt.lastentry + 1)`，第 1127–1128 行，与 `Last Entry` 计算互逆）。
  - **逆序存储是 SRH 最容易看反的地方**：`Segment List` 从最后一个要访问的 segment 写起，`Segment List[0]` 存放路径的最后一个 segment（第 1511–1515 行：“Segment List[0] contains the last segment of the [path]”；RFC 8986 第 1605–1606 行也明确 “the rightmost SID in the SRH is the first SID and the leftmost SID in the SRH is the last SID”）。
  - `Segments Left` 与 `Last Entry`：`Last Entry` 是 Segment List 最后一个元素的下标（从 0 计，第 1475–1477 行），因此地址个数为 `Last Entry + 1`；`Segments Left` 随逐段处理递减。可变/不可变规则：RFC 8754 第 2058–2063 行指出处理 SID 会修改 `Segments Left`（及配置处理时的可变 TLV），因此 `Segments Left` 可变，`Flags, Tag, Segment List` 等其余字段在处理该 SID 时不可变（第 1523–1526 行另说明基础 SRH 字段中 NH/Hdr Ext Len/Routing Type 不变而 Segments Left 可变）。
  - SRH Flags：RFC 8754 基础规范图示把全部 8 位标为 `U`（Unused，“MUST be 0 on transmission and ignored on receipt”，第 1487–1496 行），具体标志位由扩展规范注册；Scapy `IPv6ExtHdrSegmentRouting`（`inet6.py` 第 1116–1121 行）建模为 `unused1`、`protected`、`oam`、`alert`、`hmac` 位（文件头注释注明取自 draft 06 标志位）。**因此按 Scapy 字段名看到 `protected`/`hmac` 置位时，要以线上具体 RFC/扩展版本确认该 bit 含义，并检查是否与 RFC 8754 基础 U 位要求冲突**。
  - `IPv6ExtHdrSegmentRouting` 其余字段对照（`inet6.py` 第 1111–1129 行）：`len`（`ByteField`）、`type` 默认 4（第 1113 行）、`segleft`、`lastentry`（均 `ByteField` 默认 None 自动计算）、`tag`（`ShortField` 默认 0，第 1122 行）、`addresses`（`IP6ListField` 默认 `["::1"]`，按 `lastentry + 1` 个地址构造，第 1123–1124 行——**Scapy 默认构造地址是 `::1` 占位，测试流量若原样发出即带 `::1` 的 SID，监控上极易识别**）。
- SRH 节点处理伪代码（RFC 8754 §4.3.1.1 第 2071–2104 行，S01–S26）：
  - S02–S03：`Segments Left == 0` 时不再改 IPv6 目的地址，直接按 SRH `Next Header` 继续处理后续头（这也是 `End` 解封装/上层处理起点）。
  - S09–S12：计算 `max_last_entry = (Hdr Ext Len / 2) - 1`；若 `Last Entry > max_last_entry` **或** `Segments Left > Last Entry + 1`，向源地址发送 ICMP Parameter Problem（Code 0）指向 `Segments Left` 字段并丢弃包（第 2081–2086 行）。
  - S15–S21：否则 `Segments Left` 减 1（第 2089 行），把 `Segment List[Segments Left]` 复制进 IPv6 目的地址（第 2090–2091 行），再检查 IPv6 Hop Limit（≤1 回 ICMP Time Exceeded 并丢弃，第 2092–2095 行），否则 Hop Limit 减 1 并重新提交 IPv6 模块发送（第 2098–2100 行）。**因为 IPv6 DA 被逐跳重写为 SID，普通按外层五元组写的 ACL 或流量审计在 SR 中间节点看到的是 Segment List 里的 SID，而不一定是业务原始目的地址**。
- SRv6 信任域与安全边界：
  - RFC 8754 明确把 SR 域定义为可信域（第 2675–2680 行）：“The SR domain is a trusted domain ... The SR source is trusted to add an SRH ... and segments advertised within the domain are trusted to be accurate and advertised by trusted sources via a secure control plane.” 同节第 2675–2683 行说明 SR 域内不依赖 IPsec AH 来保护 SRH。
  - HMAC TLV（RFC 8754 §2.1.2，第 1764–1768 行）用于验证 SRH 是否由被授权节点按授权 Segment List 生成；校验逻辑包含 HMAC 计算窗口对应的 `HMAC Segments Left` 边界关系检查（第 1791 行：“HMAC Segments Left is less than or equal to Last Entry”），Key ID 与密钥管理由域内控制面/运维预置（第 1847–1849 行）。
  - 伪造与绕行面：SRv6 本质是源路由（Source Routing）——在 IPv6 头之后直接附带 Routing Header（Routing Type 4）就能指示中间 SRv6 节点按 Segment List 逐段跳转。如果运营商/企业 SR 域边界未对来自非可信接口（用户侧、外部互联链路）携带 SRH（Next Header 43 / 扩展头链中 Routing Type=4）的流量做过滤或丢弃，外部主机即可把流量注入内部 `End.DT4`/`End.DT6`（跨 VRF）、`End.X`（跨链路直连）等敏感 SID，绕过沿最短路径部署的安全策略。HMAC TLV 只在配置了校验的节点与指定 SID 上生效，不能把“域内信任”自动等同于“全网免疫”。

## 抓包字段拆解（MPLS/LDP、SRH、LACP、LLDP/CDP）

以下偏移均从对应协议起点算起（不是整帧第 N 字节，除特别注明外）；十六进制样例为按字段规则手工拼出的构造示意，用于核对偏移和位宽。

### A. MPLS 标签栈与 LDP 报文偏移

- MPLS 单个 32 位标签栈项（从 `0x8847` 后第 1 字节起算，偏移 `0..3`）：
  - bit 0–19（字节 0 全部 8 位 + 字节 1 全部 8 位 + 字节 2 高 4 位）：`Label`（20 位）。字节计算：`label >> 12` = 字节 0，`label >> 4` = 字节 1，`(label & 0xF) << 4` 为字节 2 高半字节。
  - bit 20–22（字节 2 中低 4 位里的高 3 位，掩码 `0x0E`）：`Exp`/`TC`/`cos`。
  - bit 23（字节 2 最低位 `0x01`）：`S`（栈底=1）。
  - 字节 3：8 位 `TTL`。
  - 构造示意：Label=`16`（`0x10`）、Exp/TC=`0`、S=`1`、TTL=`64`（`0x40`）→ 32 位值 `(16<<12)|(1<<8)|64 = 0x00010140` → 线上字节 `00 01 01 40`。若紧跟 IPv4 包（首字节 `0x45`）即栈底，Scapy 在 `s=1` 处转 `IP`（`mpls.py` 第 50–54 行）。多标签时依次排布，直到 `S=1` 的那个 4 字节项结束，后跟 IP 或伪线控制字。
- LDP PDU 与消息偏移（[RFC5036.html](上游原文/文档/RFC5036.html) 第 1650–1652、2436–2455 行）：
  - PDU 内偏移 `0–1`：`Version`（LDP 版本 1 即 `00 01`）；`2–3`：`PDU Length`（其后 PDU 内容字节数，不含这 4 字节头）；`4–9`：`LDP Identifier`（`4–7` 为 LSR ID，`8–9` 为 Label Space ID）；从偏移 `10` 开始为第一个 LDP Message。
  - 每个 Message 内：`0` 高 1 位为消息 `U-bit`，`0–1` 剩余 15 位为 `Message Type`（所以 `Label Mapping (0x0400)` 的 2 字节线上字节是 `04 00`）；`2–3` 为 `Message Length`（后随 Message ID + 参数的字节数）；`4–7` 为 `Message ID`；从偏移 `8` 起为 FEC TLV 等参数。
  - 每个 TLV 内：`0` 最高位 `U`、次高位 `F`，其余 14 位及第二字节为 15 位 `Type`（Generic Label TLV `Type=0x0200` → 若 U=F=0 线上两字节为 `02 00`）；`2–3` 为 `Length`（Value 字段长度，不含 TLV 自身 4 字节头，参见第 1750–1775 行 Length 定义）。FEC TLV `Type=0x0100`、Label Mapping `0x0400` 均可按此切分。
  - 端口过滤：发现 UDP 646（目的组播如 `224.0.0.2`）与会话 TCP 646 分开过滤；仅抓 TCP 会漏掉伪造 UDP Hello 邻接。tcpdump 授权只读过滤示例：`udp port 646 or tcp port 646`（用 `-nn -vv -X` 查看十六进制偏移，不加 `-c` 时在授权窗口内手动限时）。

### B. SRH 字节偏移（IPv6 Routing Type 4）

从 SRH 第一个字节（通常在 IPv6 固定 40 字节头之后，若前面无其他扩展头）起算：

| 偏移（字节） | 长度 | 字段 | 核对要点 |
| --- | --- | --- | --- |
| 0 | 1 | `Next Header` | 下一头协议号（如 `59` No Next Header、`41` IPv6、`4` IPv4），不是 IPv6 Routing Header 的 43（43 写在前一个头的 NH 字段） |
| 1 | 1 | `Hdr Ext Len` | 以 8 字节为单位且不含首 8 字节；无 TLV 时 `2*(n+1)`，`n = Last Entry` |
| 2 | 1 | `Routing Type` | 必须等于 `4`（RFC 8754 §2，第 1470 行）；为 0 或其他值则是传统 Source Route 或其他路由头，不是 SRH |
| 3 | 1 | `Segments Left` | 剩余待访问段数；校验规则 `Segments Left <= Last Entry + 1`（S11 第 2083 行），超界触发 ICMP Parameter Problem |
| 4 | 1 | `Last Entry` | Segment List 末项零基下标；满足 `Last Entry <= (Hdr Ext Len / 2) - 1`（S09–S10） |
| 5 | 1 | `Flags` | RFC 8754 基础版 8 位全为 U（线上应发 0，收端忽略，第 1495–1496 行）；扩展标志见对应扩展 RFC |
| 6–7 | 2 | `Tag` | 分组标记，未使用时 SHOULD 忽略（第 1500–1504 行），不参与路由跳转 |
| 8 起 | `16*(n+1)` | `Segment List[0..n]` | 每个 16 字节 IPv6 地址；**`Segment List[0]` 是最后一个跳的 SID**，当前目标 SID 通常是下标 `Segments Left`（在 S15 自减后） |
| 地址表之后 | 变长 | TLV（如 HMAC TLV） | 按各自 TLV Type/Length 解析，总 SRH 长度满足 `8*(Hdr Ext Len + 1)` 字节 |

构造示意（单 SID 路径、无 TLV）：`Next Header=59`、`Hdr Ext Len=2`（首 8B + 1×16B = 24B，`24/8 - 1 = 2`）、`Routing Type=4`、`Segments Left=1`、`Last Entry=0`、`Flags=0`、`Tag=0`，后接 16 字节 SID（例如 `2001:db8:1::1`）。若抓包工具把 `Segment List` 顺序当作「访问先后顺序」直接列出，读到的 `Segment List[0]` 其实是最后一个 segment，分析路径方向时极易画反。

### C. LACP（802.1AX）字段与字节偏移

- 封装与绑定：LACP 属于 IEEE Slow Protocols——Scapy 从 `scapy.contrib.slowprot` 导入 `SlowProtocol` 并执行 `bind_layers(SlowProtocol, LACP, subtype=1)`（[lacp.py](上游原文/scapy/scapy/contrib/lacp.py) 第 10、50 行），OVS `struct lacp_pdu` 第一个字节也是 `subtype`（注释 `/* Always 1. */`，[lacp.c](上游原文/ovs/lib/lacp.c) 第 67 行），Marker 协议 `subtype` 为 2（`SUBTYPE_MARKER` 枚举第 89–93 行）。802.1AX 标准组播目的 MAC `01:80:c2:00:00:02` 与 EtherType `0x8809` 在本地归档的 `lacp.c`/`lacp.py` 中未以宏字面量展开，属标准常识值，写卡时结合 Wireshark 实际解析再核对一次。
- `struct lacp_pdu` 总长度与字段布局（OVS `lacp.c` 第 53–85 行与 Scapy `LACP` 第 21–47 行完全互证）：
  - 整体 `LACP_PDU_LEN 110`（`lacp.c` 第 65、85 行编译期断言 `sizeof(struct lacp_pdu) == 110`）。含首字节 `subtype` 后为：
    - 偏移 `0`（1B）：`subtype`（恒 `1`）。偏移 `1`（1B）：`version`（恒 `1`，Scapy `ByteField("version", 1)`）。
    - Actor TLV（20 字节，偏移 `2–21`）：`actor_type`=`1`（偏移 `2`）、`actor_length`=`20`（偏移 `3`）——**注意这里的 `length=20` 是包含 `type+length` 2 字节头在内的整个 TLV 长度**，后接 15 字节 `struct lacp_info`（OVS `lacp_info` 结构第 53–63 行：`sys_priority` 2B + `sys_id` MAC 6B + `key` 2B + `port_priority` 2B + `port_id` 2B + `state` 1B，合计 15B，`LACP_INFO_LEN 15`）和 3 字节保留零（`z1[3]`）。对应 Scapy 字段顺序：`actor_system_priority`（2B）、`actor_system`（6B）、`actor_key`（2B）、`actor_port_priority`（2B）、`actor_port_number`（2B，注意 Scapy 把 OVS 的 `port_id` 命名为 `port_number`）、`actor_state`（1B）、`actor_reserved`（3B）（`lacp.py` 第 22–30 行）。
    - Partner TLV（20 字节，偏移 `22–41`）：`partner_type=2`、`partner_length=20`，15 字节 `partner_*` 同构字段 + 3B 保留（`lacp.c` 第 75–78 行；`lacp.py` 第 31–39 行）。Partner 字段记录的是本端**认知中**对端（partner）的系统 ID、key 与状态，攻击者伪造时可以直接反射或篡改这些字段制造状态机误判。
    - Collector TLV（16 字节，偏移 `42–57`）：`collector_type=3`、`collector_length=16`（同样含 2 字节头）、`collector_max_delay`（2B，Scapy 默认 `0` 见 `lacp.py` 第 42 行；OVS 注释规定置为 `UINT16_MAX` 即 `0xffff`，见 `lacp.c` 第 82 行——抓包看到 `ff ff` 与 `00 00` 是正常实现差异）+ 12 字节保留。
    - Terminator TLV 与尾填充（偏移 `58–109`）：`terminator_type=0`、`terminator_length=0`（`lacp.py` 第 44–45 行；注意 Terminator 的 length 字段为 0，特殊于前三种 TLV），后接 50 字节零保留填充；与 Collector 12 字节保留一起正好对应 OVS `z3[64]`（12+2+50=64，第 83 行）。
- 1 字节 `state` 掩码 8 位含义（OVS `lacp.c` 第 40–47 行精确宏值）：

| 位值 | 宏名 | 含义与伪造/异常信号 |
| --- | --- | --- |
| `0x01` | `LACP_STATE_ACT` | Activity：主动（Active）发送 LACPDU 还是被动（Passive，只回应） |
| `0x02` | `LACP_STATE_TIME` | Timeout：短超时（fast）还是长超时（slow）；OVS `LACP_FAST_TIME_TX 1000` ms vs `LACP_SLOW_TIME_TX 30000` ms（第 49–50 行），超时窗口 `LACP_RX_MULTIPLIER 3`（乘 3，第 51 行） |
| `0x04` | `LACP_STATE_AGG` | Aggregation：本链路是否可聚合（bondable） |
| `0x08` | `LACP_STATE_SYNC` | Synchronization：本链路是否与聚合组同步（只有 SYNC 链路通常才进入收集/分发） |
| `0x10` | `LACP_STATE_COL` | Collecting：链路正在接收帧（MUX 收帧态） |
| `0x20` | `LACP_STATE_DIST` | Distributing：链路正在发送帧（MUX 发帧态） |
| `0x40` | `LACP_STATE_DEF` | Defaulted：正在使用默认（缺省）partner 信息——未收到对端 LACPDU 时的状态 |
| `0x80` | `LACP_STATE_EXP` | Expired：正在使用过期的 partner 信息 |

  - 状态联动源码证据（OVS `lacp.c`）：收到超时会落到 `LACP_DEFAULTED`（第 792 行 `member->status = LACP_DEFAULTED`），并把伙伴状态改为 `|= LACP_STATE_TIME` 且 `&= ~LACP_STATE_SYNC`（第 799–800 行），同时构造外发 actor_state 时按状态附上 `ACT`（`0x01`）、`TIME`（`0x02`）、`SYNC`（`0x08`）或 `DEF`/`EXP`/`AGG`/`COL|DIST`（第 814–838 行）。判断链路是否真正正常参与聚合转发，不能只看端口 UP，应看 `SYNC`（`0x08`）与 `COL|DIST`（`0x30`）是否齐备且 `DEF`/`EXP` 未置位。Linux bonding `lacp_rate` 默认 `slow`（30 秒请求对端发一次 LACPDU），可设 `fast`（1 秒），见 [Linux-bonding.html](上游原文/文档/Linux-bonding.html) 第 612–623 行——按 `slow` 周期抓包若只抓 5 秒窗口，可能一个包都看不到（假阴性）。
- LACP 伪造面（802.1AX 机制风险）：LACPDU 无密码学认证（802.1AX 链路本地协议），任何能直接向聚合物理端口链路组播组发送帧的实体都可以伪造 LACPDU：
  - 若伪造报文的 `actor_system`（声称是合法对端交换机系统 ID）、`actor_key` 与现网一致，但把 `actor_state` 的 `SYNC` 清零或设置 `DEF`/`EXP` 位，或发出更优 System Priority 声称自己是另一个聚合器，可诱使本端把合法成员口清出聚合组或进入 `Defaulted` 状态 → 带宽骤降或流量改走单一成员。
  - 若攻击者物理接入的链路被错误地纳入同一聚合组（例如攻击者伪造 `actor_key` 使本端认为它与某个上联成员同属一个聚合器 key，或对端交换机的 port channel 配置错误允许），本端 `Distributing` 会把哈希到该成员口的流量发给攻击者端口，造成选择性的流量旁路（中间人）或黑洞。
  - `actor_system_priority`、`actor_key` 随机或快速变化（非计划内设备更换）在抓包中是明确异常信号；同物理接口收到两个不同 `actor_system` MAC 的 LACPDU 意味着对端拓扑环路、误接线或伪造。

### D. LLDP（802.1AB）与 CDP 字段拆解及伪造面

- LLDP 二层头与组播地址：
  - 目的 MAC 三选一（[lldp-tlv.h](上游原文/lldpd/src/daemon/lldp-tlv.h) 第 21–23 行）：Nearest Bridge `01:80:c2:00:00:0e`（默认，`lldp.c` 第 79 行 `mcastaddr_regular` 与第 115 行赋值）、Nearest non-TPMR Bridge `01:80:c2:00:00:03`、Nearest Customer Bridge `01:80:c2:00:00:00`（**与 802.1D STP 组地址相同**，必须按 EtherType 区分）。EtherType 固定 `0x88cc`（`ETH_P_LLDP`，[lldpd.h](上游原文/lldpd/src/daemon/lldpd.h) 第 277 行；BPF 串第 258、267–269 行）。源 MAC 为发送接口物理 MAC（`lldp.c:122` `POKE_BYTES(&hardware->h_lladdr, ...)`），若接口配置发送 VLAN 标签则插入 802.1Q 标签（`lldp.c` 第 125–130 行）。
  - lldpd BPF 过滤（`lldpd.h` 第 267–269 行）明确匹配 `ether proto 0x88cc` 且目的 MAC 为 `01:80:c2:00:00:0e`、`01:80:c2:00:00:03` 或 `01:80:c2:00:00:00`；抓包按这三个目的 MAC + `0x88cc` 覆盖最完整。
- LLDP TLV 头与字段编号（`frame.h` 与 `lldp-tlv.h` 行号互证）：
  - TLV 头 2 字节：Type 占高 7 位，Length 占低 9 位。证据在 [frame.h](上游原文/lldpd/src/daemon/frame.h) 第 85–89 行：`POKE_START_LLDP_TLV(type)` 写 `type << 9`，`POKE_END_LLDP_TLV` 用 `(pos - (tlv + 2)) & 0x01ff` 回填长度——即 **LLDP Length 只是 Value 字节数，不含 2 字节 TLV 头本身，最大 511**（9 位掩码 `0x1ff`）。
  - 固定与标准 TLV 编号（`lldp-tlv.h` 第 25–33 行）：`END=0`（End of LLDPDU）、`CHASSIS_ID=1`、`PORT_ID=2`、`TTL=3`、`PORT_DESCR=4`、`SYSTEM_NAME=5`、`SYSTEM_DESCR=6`、`SYSTEM_CAP=7`、`MGMT_ADDR=8`；组织特定 TLV 常量 `LLDP_TLV_ORG` 在 `lldp.c` 第 228 行使用。
  - 线上必带 TLV 顺序与数量（Scapy `LLDPDU` 结构校验，`scapy/contrib/lldp.py` 第 221–230 行）：`standard_frame_structure = [LLDPDUChassisID, LLDPDUPortID, LLDPDUTimeToLive, '<...>']`——最前面三个必须是 Chassis ID、Port ID、TTL（其余 TLV 在后），且 Chassis/Port/TTL 各恰好出现 1 次（`standard_multiplicities` 表第 250–259 行中这三项值为整数 `1`，第 252–254 行，而 End 与 Port Description 等为 `'*'`；Scapy 的 `LLDPConfiguration` 默认 `strict_mode` 为 `True`，见第 1252 行，不符会抛 `LLDPInvalidFrameStructure` / `LLDPInvalidTLVCount`，第 227–284 行）。伪造报文若缺 TTL 或把 System Name 放在 Chassis ID 之前，标准校验严格模式会直接判非法。
  - Chassis ID 子类型（`LLDPDUChassisID` 字典 `lldp.py` 第 348–357 行）：`0x00 reserved`、`0x01 chassis component`、`0x02 interface alias`、`0x03 port component`、`0x04 MAC address`（最常见，后接 6 字节 MAC）、`0x05 network address`、`0x06 interface name`、`0x07 locally assigned`。Port ID 子类型同理有 MAC 地址形态（Scapy 第 324、406 行对 `subtype == 0x4` 特判 MAC 长度校验）。**解析 Chassis/Port TLV 时第一个字节是 subtype，后随内容才根据 subtype 决定长度语义，不能直接把整个 Value 当字符串打印**。
  - 组织特定 TLV 子类型与 OUI（`lldp-tlv.h` 第 35–43 行，`lldp.c` 使用处）：
    - Dot1 OUI `00:80:c2`：`LLDP_TLV_DOT1_PVID`（子类型 1，带 2 字节 PVID，`lldp.c:228–230`）、`PPVID`（2，`lldp.c:237–240`）、`VLANNAME`（3，带 VLAN 名，`lldp.c:250–255`）、`PI`（4，协议身份，`lldp.c:261–264`）——这些 TLV 直接把端口的 PVID/VLAN 信息暴露给链路邻居，可用于被动推断 VLAN 规划。
    - Dot3 OUI `00:12:0f`（`lldp-tlv.h:36`）：链路聚合 TLV（`lldp.c` 第 271–275 行 `LLDP_TLV_DOT3_LA` 携带 `port->p_aggregid`，2 字节子类型后附 4 字节聚合 ID——聚合 ID 与 LACP key/aggregation ID 关联，可交叉印证物理端口是否聚合）；DCBX OUI `00:1b:21`、MED OUI `00:12:bb`（第 37–38 行）。
  - TTL 与伪造面：LLDP TTL TLV 值为 **2 字节**（`lldp.c` 第 152–154 行 `POKE_START_LLDP_TLV(LLDP_TLV_TTL)` 后 `POKE_UINT16(...)`），单位秒；邻居表项有效时间按收到的 TTL 刷新。`lldp.c` 第 153 行的三元表达式为 `shutdown ? 0 : (global ? global->g_config.c_ttl : 180)`——守护进程关闭时会主动发出 **TTL=0** 的 LLDPDU 通知对端立即清除邻居表项，因此攻击者伪造 TTL=0 的帧也可达到让对端提前删除某端口 LLDP 邻居记录的效果（对端解析是否允许被伪造帧触发删除需在隔离设备上 `写卡时核对`）。伪造 LLDP 可虚报 `System Name`、`Chassis ID`、`Management Address`、`Port ID` 或超长 TTL（在解析器 16 位范围内），让运维拓扑图（LLDP 邻居）显示虚假上联/伪设备（拓扑欺骗、掩盖真实链路），或伪造 `PVID` TLV 诱导自动 VLAN 配置机制（如 LLDP 驱动的 IP 电话/终端 VLAN 自动分配，若启用）把终端分进攻击者指定 VLAN——但**伪造方发送报文无法修改接收方本地静态配置的 `pvid`**，只有开启自动采纳对端 VLAN 建议的功能时才生效（写卡时核对设备是否开启此类联动）。
- CDP 帧结构与字段（全部按 lldpd [cdp.c](上游原文/lldpd/src/daemon/protocols/cdp.c) 与 [cdp.h](上游原文/lldpd/src/daemon/protocols/cdp.h) 逐行核对）：
  - 目的 MAC 与 LLC/SNAP：`CDP_MULTICAST_ADDR` = `{0x01, 0x00, 0x0c, 0xcc, 0xcc, 0xcc}`（`cdp.h` 第 21 行）。`cdp_send`（`cdp.c` 第 41 行）组包顺序：
    - 字节 `0–5` 目的 MAC `01:00:0c:cc:cc:cc`，`6–11` 源 MAC（`h_lladdr`），`12–13` 是 **IEEE 802.3 长度字段而不是 EtherType**（第 77–81 行 `POKE_SAVE(pos_len_eh)` 暂存位置，第 248 行回填 `POKE_UINT16(end - pos_llc)`，即 LLC 起到包尾的字节数）。
    - 随后 8 字节 LLC/SNAP（第 84–88 行）：DSAP `0xaa`、SSAP `0xaa`、Control `0x03`，Cisco OUI `LLC_ORG_CISCO` = `{0x00, 0x00, 0x0c}`（`cdp.h` 第 31 行），PID `LLC_PID_CDP` = `0x2000`（`cdp.h` 第 33 行，按 `POKE_UINT16` 写为 `20 00`）。
    - 相对整帧偏移：CDP 头起始在整帧偏移 `22`（14 字节以太头 + 8 字节 LLC/SNAP）。若用 `ether proto 0x2000` 去 tcpdump 过滤 CDP **什么也抓不到**，正确过滤是 `ether dst 01:00:0c:cc:cc:cc` 或 `ether[12:2] <= 1500 and ether[20:2] = 0x2000`（注意偏移计算：`ether[20:2]` 对应 LLC 后 OUI 结束处 PID：以太 14 + LLC 控制 3 + OUI 3 = 20，PID 在字节 `20–21`）。
  - CDP 固定 4 字节头（`cdp.c` 第 92–96 行，相对整帧偏移 `22–25`）：`Version`（1B，第 92 行默认 v2 传 2）、`TTL`（**1 字节**，第 93 行 `POKE_UINT8(...)`，默认 180 秒，即最大 255 秒）、`Checksum`（2 字节，`POKE_UINT16`）。
    - 校验和范围与验证：第 249 行 `checksum = frame_checksum(pos_cdp, end - pos_cdp, ...)` 从 CDP 版本字节起算到帧尾；接收端第 369–378 行校验失败（`cksum != 0`）记录 `"incorrect CDP/FDP checksum for frame received on %s (%d)"` 并丢弃。**所以伪造 CDP 工具必须算对 CDP 段校验和，漏算校验和的假 CDP 会被真实 lldpd 丢弃**；而 TCP/IP 卸载不影响链路层 CDP 校验和（CDP 没有 IP 层）。
  - CDP TLV 头约定（与 LLDP 相反！）：`POKE_START_CDP_TLV` 先写 2 字节 `Type`、再暂存位置写 2 字节占位 `Length`（`frame.h` 第 92 行），`POKE_END_CDP_TLV` 回填 `htons(pos - tlv + 2)`（第 94 行），其中 `tlv` 指向 Length 字段、已跳过 Type 字段——因此 `pos - tlv + 2` 包含 Type(2B) + Length(2B) + Value，即 **CDP TLV Length 包含自身 4 字节 TLV 头**（与 LACP `length=20` 含头类似，和 LLDP `Length` 不含头正好相反，是三套协议最易混淆的点）。
  - CDP TLV 编号与能力位（`cdp.h` 第 44–64 行）：`CHASSIS=1`（Device ID，常见字符串）、`ADDRESSES=2`（地址列表，`CDP_ADDRESS_PROTO_IP=0xcc` 标识 IPv4，第 56 行）、`PORT=3`（本地端口名，如接口名）、`CAPABILITIES=4`（4 字节能力掩码）、`SOFTWARE=5`（软件版本字符串）、`PLATFORM=6`（硬件平台型号字符串）、`NATIVEVLAN=10`（本征 VLAN ID，2 字节值，第 50 行与 `cdp.c` 第 554 行解析分支）、`POWER_CONSUMPTION=0x10`、`POWER_REQUESTED=0x19`、`POWER_AVAILABLE=0x1A`。能力位：`CDP_CAP_ROUTER 0x01`、`TRANSPARENT_BRIDGE 0x02`、`SOURCE_BRIDGE 0x04`、`SWITCH 0x08`、`HOST 0x10`、`IGMP 0x20`、`REPEATER 0x40`（`cdp.h` 第 58–64 行；`lldpd` 发送时在 `cdp.c` 第 148 行打包 `CDP_TLV_CAPABILITIES` 4 字节值，`POKE_UINT32` 编码）。
  - 解析细节（`cdp.c` 第 372–392、415–555 行）：接收解析先按长度字段切分以太头与 LLC（`len_eth - 8`，第 370 行），跳过头字段后 `PEEK_UINT8` 读 `port->p_ttl`（第 392 行），随后 `switch` 分发各 `CDP_TLV_*` 并调用 `CHECK_TLV_SIZE` 校验最小长度（如 Capabilities 要求至少 4 字节，第 536 行）；`Software` 与 `Platform` 字符串拼接进 `chassis->c_descr`（第 613–636 行，平台描述还附 `" running on\n"` 分隔）。伪造 CDP 即可让对端（包括交换机或安全运维的 CDP/LLDP 拓扑采集）记录错误的设备型号、软件版本、管理 IP 与 Native VLAN——例如伪造 `Native VLAN` 与实际不符可能触发运维误判或接入安全策略误配（部分交换机对收到不一致 Native VLAN 的 CDP 会打 Native VLAN mismatch 日志）。

### 伪造面横向小结（防守对照）

| 协议 | 是否自带认证/完整性 | 关键伪造影响 | 天然链路/端口约束与失效条件 |
| --- | --- | --- | --- |
| MPLS（数据面） | 无标签认证、无加密 | 利用已知标签直接 LSP 交换绕过 IP ACL、标签黑洞或环路 | 依赖攻击者报文到达已启用 MPLS 交换的接口且标签在 ILM 有效 |
| LDP | TCP MD5（TCP 646）可选；UDP 646 Hello 不受保护 | 虚假 FEC/Label Mapping 劫持 LSP、伪造 Hello 触发会话重置 | 标签过滤策略、LDP 会话认证配置可阻断部分伪造；同链路面优先 |
| SRv6（SRH） | 域内信任假设；HMAC TLV 可选 | 非授权源指定 Segment List 跨 VRF（End.DT*）或绕行安全路径 | 边界丢弃非可信接口入向 SRH（Routing Type 4）可阻断外部注入；HMAC 需逐点启用 |
| LACP（802.1AX） | 无认证 | 伪造 `actor_state`/`key` 拆散聚合组、把流量哈希旁路到伪成员 | 只影响物理链路本地聚合关系；链路本地目的 MAC 一般不可路由跨三层 |
| LLDP（802.1AB） | 无认证（LLDP 本身无密码字段） | 虚报邻居拓扑/端口/PVID/超长 TTL，诱导自动配置 | 链路本地组播一般不跨二层桥转发（Nearest Bridge `...:0e` 被 802.1Q 桥设计为不转发，但同一二层域内接入主机可直接收到/发出）；交换机如透传组播则影响半径扩大 |
| CDP | 仅 2 字节校验和（防传输错误，不防伪造，但伪包必须算对） | 虚报设备型号/版本/管理 IP/Native VLAN，欺骗拓扑与触发 mismatch 日志 | 目的 `01:00:0c:cc:cc:cc` 链路本地组播，通常限于同一二层段 |

## 检测观测与核对清单

- 抓包与流特征信号：
  - MPLS/LDP：非 LSR 接口或接入 VLAN 上出现 `ether proto 0x8847`/`0x8848` 帧；数据面标签值 `0` 不在栈底、`label=1` 在 `S=1`、`label=3` 出现在数据平面；UDP 646 来自未授权源向组播组发 Hello；TCP 646 会话对端不在 LDP 邻居白名单；LDP `Label Mapping (0x0400)` 携带外部/保留地址段 FEC 或同 FEC 的标签绑定频繁更换下一跳；未知 TLV `U=0` 触发大量 Notification 或 `U=1,F=1` 的不透明 TLV 穿透。
  - SRv6：网络边界收到入向 IPv6 含扩展头链中 Routing Type=`4` 的报文（外层 Next Header `43` 或经逐跳/目的选项头串联到 `43`）；SRH 字段违规：`Routing Type != 4` 或非标准 Hdr Ext Len（不满足 `max_last_entry` 检查触发 ICMP Parameter Problem Code 0 激增）、`Segments Left > Last Entry + 1`、Segment List 中出现非域内规划 Locator 前缀的 SID、`End.DT*`/`End.X` 等敏感 Function 段出现在来自用户侧接口的 SRH 里。
  - LACP：同一物理端口收到多个不同 `actor_system` MAC 的 LACPDU；`actor_key` 与绑定基线不符；`state` 中 `DEF(0x40)`/`EXP(0x80)` 反复置位、`SYNC(0x08)` 频繁清零；LACPDU 发送间隔从 30s（slow）突变为 1s（fast）或反向异常；物理口 UP 但 LACP 状态长期停留在 `LACP_DEFAULTED`（OVS `lacp.c:98`）。
  - LLDP/CDP：LLDP 目的 MAC 不在三个标准组播地址内却标 `0x88cc`；LLDP 前三个 TLV 顺序不是 Chassis(1)/Port(2)/TTL(3)、Chassis/Port 子类型与值长度不符（如 subtype `0x04` MAC 地址但非 6 字节）、TTL 突变为极大值；CDP 帧校验和错误日志（lldpd 的 `"incorrect CDP/FDP checksum"`，`cdp.c` 第 378 行）增多；同一交换机端口邻居表里的 `Chassis ID`/`System Name`/`Management Address`/`Platform`/`Native VLAN` 频繁变化或一台物理口报告多个上游机箱。
- 日志与事件字段：
  - mpls/ldp 相关：路由器 syslog/SNMP/NETCONF 中的 LDP 会话状态变化（Operational/Non-Operational）、`LDP Identifier`（前 4B LSR ID + 后 2B label space）、邻居地址、hello/session hold timer 到期、TCP MD5 认证失败、FEC/标签绑定数量突增；抓包字段 `mpls.label`、`mpls.bottom`/`s`、`mpls.ttl`、`ldp.msg.type`、`ldp.msg.length`、`ldp.tlv.type`、`ldp.tlv.uf`（具体 Wireshark 显示过滤字段名以本机 Wireshark `tshark -G fields` 输出核对，写卡时核对）。
  - SRH 字段：IPv6 `nexthdr` 链、`routing type`（4）、`hdr ext len`、`segments left`、`last entry`、`flags`、`tag`、每个 `Segment List[i]` 地址及 HMAC TLV 校验通过/失败计数（支持 SRv6 的路由器/智能网卡统计项，字段名写卡时核对）。
  - LACP/LLDP/CDP 字段：交换机侧 LACP 成员状态（Collecting/Distributing/Synchronization/Defaulted/Expired）、bond/channel ID、System Priority 与 System ID、Partner System ID/Key；LLDP/CDP 邻居表字段（`chassis_id_subtype`、`chassis_id`、`port_id`、`ttl`、剩余老化秒数、`management_ip`、`system_name`、`system_capability`、`native_vlan`、`pvid`、`aggregated_port_id`）；LLDP 报文接收/丢弃计数（如 lldpd 日志中的目的 MAC 拒绝，见 `lldp.c` 第 679 行 `"frame not targeted at LLDP multicast address received on %s"`）。
- 误报边界：
  - Scapy 默认值不等于协议标准默认值：Scapy `VXLAN` 默认 UDP 8472（本篇交叉提醒）、`MPLS` 默认 `label=3`（`mpls.py` 第 43 行默认标签恰好是 `3`！用它造测试包若只改 `s`/`ttl` 会发出保留标签 `3`）、`LACP` 默认 `collector_max_delay=0`（而 OVS 置 `UINT16_MAX`）、SRH `addresses` 默认 `["::1"]`（`inet6.py` 第 1123 行）。基于 Scapy 自写抓包生成/回放测试集时必须先修正这些字段再比对，否则测试样本本身就偏离真实设备流量。
  - 正常的主备切换、光纤闪断、交换机重启会让 LACP 进入 `Defaulted/Expired`、让 LLDP/CDP 邻居暂时消失或更新；结合物理接口光模块 up/down 日志关联排除。
  - PSP/USP Flavor（RFC 8986 第 1386–1389 行）会让 SRH 在终点前被合法弹出；在尾跳之后才抓包看不到 SRH 不是丢包异常。同理 MPLS PHP（Implicit NULL）会让倒数第二跳之后的链路不再携带外层 VPN 标签，端到端多点抓包看到的标签层数本来就不同。
  - 交换机启用组播/链路本地协议过滤（或 STP 拓扑变化瞬间 MAC 泛洪）会改变 LLDP/CDP 可见范围；镜像口不在同一链路本地段时“没抓到 LLDP”不能推断链路未运行 LLDP。
- 关联阅读：[VLAN与STP保护机制](VLAN与STP保护机制.md)（802.1Q 标签与 `01:80:C2:00:00:0X` 组播组背景）、[VXLAN与EVPN控制面机制](VXLAN与EVPN控制面机制.md)（叠加隧道与 EVPN 标签/VNI 关系）、[BGP机制与劫持复现边界](../路由协议安全/BGP机制与劫持复现边界.md)（MP-BGP 标签/VPN 路由与 RPKI 边界）、[网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 来源与许可

- 来源：IETF RFC 3031（MPLS Architecture，https://www.rfc-editor.org/rfc/rfc3031.html ）、RFC 3032（MPLS Label Stack Encoding，https://www.rfc-editor.org/rfc/rfc3032.html ）、RFC 5036（LDP Specification，https://www.rfc-editor.org/rfc/rfc5036.html ）、RFC 8754（IPv6 Segment Routing Header，https://www.rfc-editor.org/rfc/rfc8754.html ）、RFC 8986（SRv6 Network Programming，https://www.rfc-editor.org/rfc/rfc8986.html ），2026-12-24 取得，许可见各文档版权条款；快照链接：[RFC3031.html](上游原文/文档/RFC3031.html)、[RFC3032.html](上游原文/文档/RFC3032.html)、[RFC5036.html](上游原文/文档/RFC5036.html)、[RFC8754.html](上游原文/文档/RFC8754.html)、[RFC8986.html](上游原文/文档/RFC8986.html)。**独立归档，不并入自写 MIT 内容**。
- 来源：openvswitch/ovs（https://github.com/openvswitch/ovs ），固定提交 `64638dac3fc5d122e01a1236fb8a2d959b9e82e4`，2026-12-24 取得，Apache License 2.0（[上游原文/ovs/LICENSE](上游原文/ovs/LICENSE)）；**独立归档，不并入自写 MIT 内容**。
- 来源：lldpd（https://github.com/lldpd/lldpd ），固定提交 `103310b724be7e0f758ce12b11fd13a5da6b4338`，2026-12-24 取得，ISC License（[上游原文/lldpd/LICENSE](上游原文/lldpd/LICENSE)）；**独立归档，不并入自写 MIT 内容**。
- 来源：secdev/scapy（https://github.com/secdev/scapy ），固定提交 `2c5f2d326c8be8ec1923be3143c378dc91057c67`，2026-12-24 取得，GNU GPL v2（[上游原文/scapy/LICENSE](上游原文/scapy/LICENSE)）；**独立归档，不并入自写 MIT 内容**。
- 来源：Linux 内核官方文档 Linux Ethernet Bonding Driver HOWTO（https://www.kernel.org/doc/html/latest/networking/bonding.html ），2026-12-24 取得，遵循内核文档版权许可（[Linux-bonding.html](上游原文/文档/Linux-bonding.html)）。**独立归档，不并入自写 MIT 内容**。完整清单与校验值见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：IEEE 802.1AX/802.1AB 标准原文未归档，LACP 与 LLDP 字段细节以 OVS、lldpd、Scapy 开源实现为公开核对依据；LACP 目的 MAC `01:80:c2:00:00:02` 与 EtherType `0x8809` 未在本地归档源文件中以宏字面量出现，已标注写卡时结合抓包复核；Wireshark/tcpdump 具体显示过滤器名称写卡时以本机版本核对。本文未发送任何伪造协议报文，所有十六进制序列均为字段拆解示意。
- 证据状态：文档核对。
