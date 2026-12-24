# DHCPv4、中继代理 Option 82 与接入防护机制（R-DEEP-114）

- 范围：DHCPv4（RFC 2131 / RFC 2132）报文与租约状态机、中继代理信息选项 Option 82（RFC 3046）与 Link Selection（RFC 3527）、Rogue DHCP 与租约耗尽原理、DHCP Snooping / Dynamic ARP Inspection（DAI）的前置条件与失效边界，附只读抓包与租约命令卡。
- 与已有材料的关系：库内 [Zeek dhcp.log 说明](../../Zeek日志/Zeek地址分配/原文.md) 提供了 `dhcp.log` 字段样例，但此前缺少对 DHCP 协议机制、中继 Option 82 与 Snooping/DAI 前置条件的专门拆解。本卡补齐这一层；DHCPv6 与 IPv6 RA/RDNSS 见同目录 [IPv6_ND与RA安全机制.md](IPv6_ND与RA安全机制.md)，二层端口与 VLAN 基础见 [VLAN与STP保护机制.md](../二层与叠加/VLAN与STP保护机制.md)。
- 安全边界：仅用于授权隔离环境与自有网络的防御核对。本文不发送伪造 DHCP Offer/Ack/Request、不运行 DHCP 服务端或客户端压力工具、不给出针对第三方生产网络的投毒步骤。示例地址只用文档段 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24` 和私网 `192.168.0.0/16`；占位符统一 `<IFACE>`、`<LEASE_FILE>` 等尖括号形式。导入与检索本文不执行任何代码。
- 证据状态：`文档核对`（逐行核对 IETF RFC 官方 HTML 快照、ISC DHCP `v4_4_3` 源码与手册、库内已归档 Zeek 官方文档；未运行 `dhcpd`、`dhcrelay` 或交换机过滤策略，未做抓包实测）。

## 机制与材料拆解

### 1. 为什么 DHCP 天然没有“服务器身份”这一说（RFC 2131 明文结论）

[RFC2131.html 第 2392–2415 行](上游原文/文档/RFC2131.html) 的 §7 Security Considerations 写得很直白：

- “DHCP in its current form is quite insecure”（第 2398–2399 行）：协议直接跑在 UDP/IP 上，且常被用于无盘主机，难以预置密码或密钥。
- “Unauthorized DHCP servers may be easily set up”（第 2409–2415 行）：未授权服务器可下发错误/重复的 IP 地址、错误路由信息（含 spoof router）、伪造 DNS 服务器地址；这些配置一旦落地，“an attacker can further compromise affected systems”。
- 客户端侧同样无身份认证：恶意客户端可冒充合法客户端取走本属于别人的租约信息，或在动态分配下独占地址资源（第 2417–2421 行）。

因此 Rogue DHCP 的有效防御不能建立在“客户端核对服务器凭据”上（传统客户端默认不做），而必须建立在**二层入口约束（哪些端口允许出现服务器报文）**与**网络可达性隔离**之上。DHCP 的“受信任/非信任”概念本质上是网络设备端口属性，不是协议内的密码学信任。

### 2. 报文格式、端口、Magic Cookie 与消息类型

- **UDP 端口与报文封装**：客户端发往服务器的报文目的端口为 `67`，服务器发往客户端的报文目的端口为 `68`（[RFC2131.html 第 1235–1238 行](上游原文/文档/RFC2131.html)）。注意方向语义是“服务器侧端口 67 / 客户端侧端口 68”，经中继转发时中继与服务器的源端口、目的端口仍按这条规则，所以只匹配 `udp.srcport == 68` 会漏掉跨网段服务器到中继的回包。
- **固定头与 Options 区**：DHCP 沿用 BOOTP 固定头（`op`、`htype`、`hlen`、`hops`、`xid`、`secs`、`flags`、`ciaddr`、`yiaddr`、`siaddr`、`giaddr`、`chaddr` 等），变长 Options 区开头必须是 4 字节 `magic cookie`（与 RFC 1497 相同，第 682 行；十六进制即 `63 82 53 63` 对应 `99.130.83.99`，文档编号 `99.130.83.99` 为点分十进制记法），最后一个选项必须是 `End`（值 255，第 1222–1233 行）。ISC 中继代码也显式检查这个 cookie：非 DHCP（纯 BOOTP）报文不追加中继选项直接转发（[dhcrelay.c 第 1223–1226 行](上游原文/isc-dhcp/relay/dhcrelay.c) 注释 `it's a bootp packet`）。
- **Option 53 与 Option 54**：[RFC2132.html 第 1469–1484 行](上游原文/文档/RFC2132.html) 规定 Option 53 `DHCP Message Type` 长度 1，取值 `1`=`DHCPDISCOVER`、`2`=`DHCPOFFER`、`3`=`DHCPREQUEST`、`4`=`DHCPDECLINE`、`5`=`DHCPACK`、`6`=`DHCPNAK`、`7`=`DHCPRELEASE`、`8`=`DHCPINFORM`。源码宏一一对应：[dhcp.h 第 142 行](上游原文/isc-dhcp/includes/dhcp.h) `DHO_DHCP_MESSAGE_TYPE = 53`，第 168–175 行 `DHCPDISCOVER` 到 `DHCPINFORM`。Option 54 `Server Identifier` 值为服务器 IP（RFC 2132 §9.7 第 1491–1502 行）：服务器用它让客户端区分多个 Offer；客户端在 `DHCPREQUEST` 中放入它表示“我选哪一家 Offer”，服务端代码据此置位 `got_server_identifier`（[dhcp.c 第 2227–2230 行](上游原文/isc-dhcp/server/dhcp.c)）。
- **四个关键地址字段的分工**：`ciaddr` 是客户端当前正在使用的地址（续租/重绑定时填写）；`yiaddr` 是服务器“给予”客户端的地址（Offer/Ack 中有效，[RFC2131.html 第 714–716 行](上游原文/文档/RFC2131.html)）；`chaddr` 是客户端硬件地址；`giaddr` 是中继代理地址，用来给服务器判断该把租约分进哪个子网、回包交给哪个中继。`giaddr=0` 且 `ciaddr=0` 时，服务器按广播位决定向 `0xffffffff` 广播还是向客户端 MAC/`yiaddr` 单播回包；而当 `giaddr=0` 时 `DHCPNAK` 一律广播（RFC 2131 第 1270–1275 行）。

### 3. DORA、续租 T1/T2 与 ISC 租约状态文件

- **首次分配 DORA（§3.1，[RFC2131.html 第 699–718 行](上游原文/文档/RFC2131.html)）**：1) 客户端在本地物理子网广播 `DHCPDISCOVER`（可建议期望地址与租期，BOOTP 中继可把它转发给非本子网服务器）；2) 各服务器回 `DHCPOFFER`，地址放在 `yiaddr`，且规范明确“Servers need not reserve the offered network address”（第 714–717 行）——即 Offer 阶段地址未必已被锁定；3) 客户端选定一个服务器后广播/单播 `DHCPREQUEST` 并带 Option 54 指明所选服务器，同时请求维持参数；4) 选中服务器回 `DHCPACK` 正式建立租约，其他未被选中的服务器知道租约未给自己，释放自身 Offer 状态。`DHCPDECLINE`（客户端发现地址冲突）与 `DHCPRELEASE`（主动释放）不在 DORA 四步之内。
- **续租状态机（§4.4.5，第 2203–2268 行）**：`T1` 进入 `RENEWING`，向原签发服务器**单播**发 `DHCPREQUEST` 并设 `ciaddr` 为当前地址（第 2207–2208、2217–2219 行）；`T2` 进入 `REBINDING`，向任意服务器**广播** `DHCPREQUEST`（第 2241–2243 行）。`T1` 默认 `0.5 × 租期`，`T2` 默认 `0.875 × 租期`（第 2247–2249 行），`T1 < T2 < 租期到期时刻` 为强制约束（第 2210–2212 行）。重传间隔按“距 T2 或租约剩余时间的一半、下限 60 秒”退避（第 2259–2263 行）；租约到期仍未收到 ACK 则回 `INIT` 重新初始化并立即停止网络处理（第 2265–2268 行）。
- **对检测的直接推论**：正常 `DHCPREQUEST` 在 T1 阶段多为单播，不一定再广播到同网段抓包点；只看广播报文做“有没有 DHCP 活动”的判断会漏掉单播续租。反之，非授权网段突然大量广播 `DHCPDISCOVER` 且 `chaddr` 高频变化，才是地址池探测/耗尽的特征形态。
- **ISC 租约文件格式**：见 [dhcpd.leases.5 第 209–218、260–266 行](上游原文/isc-dhcp/server/dhcpd.leases.5)。每个租约记录含 `starts`/`ends` 起止时间，以及 `binding state active|free|abandoned` 和 `next binding state`。只读核对租约表时，`active` 才是当前生效租约，`free` 是可分配空闲，`abandoned` 是被服务器判定冲突而搁置的地址（大量 `abandoned` 可能指向伪造冲突或网络环路）。

### 4. Option 82（RFC 3046）与中继 `-m` 模式：跨网段定位的锚点，也是最容易被误配的一环

Option 82 解决的是跨网段场景下的两个问题：服务器按“客户端实际接入链路/端口”分池，而不是只看客户端自身地址；回程/审计能定位到具体接入电路。RFC 3046 第 1 节列出它要防的风险：地址池耗尽（“requests with fabricated client MAC addresses”，第 201–203 行）与客户端标识字段伪造（第 203–206 行），方法是由**可信的电路接入设备**在转发请求里加入电路信息（第 209–211 行）。

- **编码格式（[RFC3046.html 第 225–266 行](上游原文/文档/RFC3046.html)）**：容器 Option Code 为 `82`，内容是一串 `SubOpt / Len / Value` 元组；子选项 1 = `Agent Circuit ID`，子选项 2 = `Agent Remote ID`。容器内**没有 pad 子选项，也不以 255 结束**（第 251–253 行），子选项长度可以为 0、顺序不必按编号递增（第 257–258 行）。Circuit ID 编码本中继收到请求的电路标识（格式为厂商相关），Remote ID 编码远端主机/线路标识，应作为管理上对特定远端端点唯一的不透明对象（[dhcp-options.5 第 1345–1366 行](上游原文/isc-dhcp/common/dhcp-options.5)）。因此在 SIEM 里把 `circuit-id` 当固定 ASCII 端口名解析，遇到封装十六进制/字节串的厂商实现就会解析错位，厂商格式需「写卡时核对」。
- **RFC 3046 §2.1 的准入与丢弃规则（第 281–302 行）**：
  - 追加 Option 82 功能整体 SHOULD 可配置，且 **SHOULD 默认关闭**（第 283–285 行）。
  - 中继若添加该字段，SHALL 放在 DHCP options 字段的**最后一个选项位置、End(255) 之前**（第 288–291 行）。
  - 核心防伪规则：从**非信任电路（untrusted circuit）**收到 `giaddr` 为 0（说明自己才是第一跳中继）却已带有 Relay Agent Information 的报文，**SHALL 丢弃并递增错误计数**（第 293–296 行）。客户端在二层直接塞入假 Option 82，在第一跳路由器/交换机被这条规则拦截。
  - **为什么还有“`giaddr=0` 带 Option 82”的合法包**：RFC 3046 紧接着给出例外（第 297–302 行）——`untrusted` 的对立面是 `trusted circuit`，若上游存在可信下游二层网桥（bridge）只追加 Option 82 但不设 `giaddr`，第一跳中继**不应再加第二个 Option 82**，而是正常设置 `giaddr` 后转发。所以“带 Option 82 且 `giaddr=0` 一律是攻击”是错误判据，关键看该包入端口被划为信任还是非信任。
  - 已带非零 `giaddr` 的包：若该 `giaddr` 冒充本机地址则必须丢弃；否则 SHOULD 不修改 `giaddr`、**不再追加** Option 82 直接转发（第 361–367 行）——级联中继（双层 relay）下不会无限叠加。
- **ISC `dhcrelay` 源码与手册对照（比纯规范多读出的细节）**：
  - `agent_relay_mode` 源码默认值是 `forward_and_replace`（[dhcrelay.c 第 93–96 行](上游原文/isc-dhcp/relay/dhcrelay.c)）；`-a` 等参数开启 `add_agent_options = 1`（第 425、483、550 行）。
  - 转发逻辑在 [dhcrelay.c 第 960–982 行](上游原文/isc-dhcp/relay/dhcrelay.c)：先检查入接口是否有 `INTERFACE_DOWNSTREAM` 标志（非下游口直接丢弃，第 960–963 行），调用 `add_relay_agent_options` 返回长度 0 就丢包（第 968–970 行）；若 `giaddr` 仍为 0 则设为本机入接口地址（第 977–978 行），`hops` 超过 `max_hop_count` 则丢弃（第 979–982 行）。`hops` 上限是防转发环路消耗的第一道闸。
  - 对“包里已经有 Option 82”的处理见 [dhcrelay.c 第 1280–1308 行](上游原文/isc-dhcp/relay/dhcrelay.c) 与 [dhcrelay.8 第 266–274 行](上游原文/isc-dhcp/relay/dhcrelay.8)：手册写明若已有 Option 82 且 `giaddr` 未设置，“DHCP standard requires that the packet be discarded”；若 `giaddr` 已设置，四种模式分别为 `append`（保留原有再追加自己的一套）、`replace`（替换原有）、`forward`（原样转发）与 `discard`（丢弃整个包，代码 `return (0)` 第 1298–1299 行）。源码 `forward_and_append` 分支用 `goto skip` 保留原字段（第 1294–1295 行），而 `forward_and_replace` 跳到后面跳过原字段重写（第 1300–1307 行）。注意 [dhcrelay.c 第 1284 行](上游原文/isc-dhcp/relay/dhcrelay.c) 还有一个解析顺序细节：若 Option 82 出现在 DHCP Message Type 之前，代码认为顺序反常并 `goto skip` 暂不动它。
  - **回程防串线计数器**：[dhcrelay.c 第 63–72 行](上游原文/isc-dhcp/relay/dhcrelay.c) 定义了 `drop_agent_mismatches`、`corrupt_agent_options`、`missing_agent_option` 等全局计数。在服务器回程报文处理中，按 Option 82 的 `circuit-id` 反查本机出接口（`find_interface_by_agent_option`）：查不到匹配项且 `drop_agent_mismatches` 非零时丢弃回包（第 1068–1074、1114–1118 行），电路 ID 子选项长度越界或结构损坏时递增 `corrupt_agent_options` 并返回错误（第 1155–1162 行）。这组计数器把“服务器回包里的 Option 82 与本地电路对不上”变成了可观测信号。
- **RFC 3527 Link Selection（子选项 5）与 `giaddr` 解耦**：有些场景中继希望服务器用地址 A 给客户端选子网，却把回包发给地址 B（如管理地址/另一接口）。Link Selection 子选项携带子网内任意一个地址，服务器与该子网掩码做与运算得到子网来选池（[RFC3527.html 第 169–177 行](上游原文/文档/RFC3527.html)），子选项编号为 `5`（第 269–271 行）。ISC 用 `-U <ifname>` 开启（[dhcrelay.8 第 276–290 行](上游原文/isc-dhcp/relay/dhcrelay.8)）：只对直连且 `giaddr=0` 的包添加该子选项，子选项里放原入链路地址，而把报头 `giaddr` 改为 `-U` 指定接口的地址；手册还警告只应在一个接口上启用，否则转发链路重包可能“wipe out the initial agent option containing the link selection”而留下改过的 `giaddr` 导致转发去向异常（[dhcrelay.8 第 292–303 行](上游原文/isc-dhcp/relay/dhcrelay.8)）。RFC 3527 自身安全节也警告：Link Selection 或 Subnet Selection（RFC 3011）能让恶意客户端突破本子网地址池限制，实施更彻底的跨池地址耗尽（[RFC3527.html 第 253–258 行](上游原文/文档/RFC3527.html)）。

### 5. 服务端视角：为什么客户端 RENEW 包里没有 Option 82 不一定是伪造

[dhcp.c 第 148–169 行](上游原文/isc-dhcp/server/dhcp.c) 的源码注释把这一常见误报解释得很清楚：普通中继软件要追加 Option 82，前提是它“参与”了客户端到服务器的报文转发——这里的“中继代理”指软件实体，不是物理路由器硬件，所以路由器转发了报文并不等于路由器里的 relay 软件经手过它。当 `giaddr=0` 时，也可能是无地址的二层接入设备在追加 agent 选项。而在客户端进入 RENEW（续租）状态后直接单播时，报文可能根本不携带 agent 选项，因此服务器必须“pretend the last values we observed were provided”。

对应代码在 [dhcp.c 第 170–192 行](上游原文/isc-dhcp/server/dhcp.c)：当报文为 `DHCPREQUEST` 且 `ciaddr != 0`、`giaddr == 0`、包内没有 agent 选项时，按 `ciaddr` 查租约（`find_lease_by_ip_addr`），若该租约存有 `lease->agent_options` 且 `lease->ends >= cur_time`（租约尚未过期），就复用租约里缓存的旧 Option 82；已过期租约则跳 `nolease` 让它走完整流程重新获取 Option 82。安全含义：

1. 这避免了合法客户端续租因缺 Option 82 被服务器误拒，是 ISC 针对二层 Option 82 拓扑做的工程兼容；
2. 反过来看，**单播 `DHCPREQUEST` 缺 Option 82 在正常网络中大量存在**，不能作为伪造包特征；真正强异常是“广播 Discover/Offer 侧出现非授权源”或“同一个接入电路 ID 在短时间内对应异常多的陌生 MAC 地址”；
3. 若攻击者通过非信任二层端口直接触达服务器（绕过了会剥离/重写 Option 82 的第一跳中继），报文就可能带假 Option 82 或缺 Option 82，所以服务器 ACL 必须与接入侧 Snooping 配合，不能只靠服务器端解析 Option 82。

### 6. Rogue DHCP、抢答与地址池耗尽：攻击者实际利用的窗口

按第 1–4 节机制归纳，攻击路径分为两类，防御抓手完全不同：

1. **伪装服务器抢答（Rogue DHCP Server）**：攻击者在同一二层广播域内监听客户端广播的 `DHCPDISCOVER`（或客户端 Rebinding 阶段广播的 `DHCPREQUEST`），比合法服务器更快回 `DHCPOFFER` 和随后的 `DHCPACK`。客户端接受第一个符合 `xid` 且参数可接受的 Offer 后，会拿到攻击者给出的 `yiaddr`、默认网关（Option 3）、DNS 服务器（Option 6）和租期。后果是后续流量网关指向攻击者形成 MITM，或 DNS 解析被改向。防御抓手：**接入交换机 DHCP Snooping 非信任端口直接丢弃源/目的指向服务器的报文（特别是发往 UDP 67 的服务器侧 Offer/Ack，及流向广播/服务器的 DHCP 服务器流量）**，只允许显式信任的上联口通向下游 DHCP 服务器。
2. **耗尽地址池与伪造续租（Resource Exhaustion）**：攻击者用大量伪造的 `chaddr`/Client-ID 发 `DHCPDISCOVER` 并在多 Offer 环境下以随机 Option 54 策略挑选或并发发 `DHCPREQUEST` 占用租约。因为 Option 54 标识了目标服务器（RFC 2132 第 1497–1500 行），跨网段中继环境里构造带特定 Option 54 的广播 REQUEST 还能迫使多个中继同时把请求送往目标服务器。防御抓手：接入侧端口速率限制 + Option 82 绑定到物理端口/VLAN + 服务器按 `circuit-id` 做每电路分配上限（厂商策略语法「写卡时核对」），并把 DHCP Snooping 绑定表作为 DAI 的数据源（见下一节）。

### 7. DHCP Snooping 与 Dynamic ARP Inspection（DAI）的前置条件链

厂商 CLI 不统一（各品牌 trust/trusted 关键字、VLAN 绑定和 Option 82 开启策略差异很大，未在本卡归档，相关命令语法一律「写卡时核对」），但规范与实现逻辑给出了一条清晰的依赖链，按下表核对策略即可，无需绑定具体 CLI：

| 层级 | 机制 | 依赖的前置条件 | 漏配时的失效模式 |
| --- | --- | --- | --- |
| 1 | 接口信任划分 | 默认所有面向终端/非授权下游的端口为非信任；仅合法 DHCP 服务器方向与级联受控交换机的上联口显式标记为信任 | 上联口漏标信任 → 合法服务器 Offer/Ack 被拦，全网断地址；把普通接入口误标信任 → 接入口直接成为 Rogue DHCP 合法入口 |
| 2 | Option 82 插入策略 | 接入交换机/第一跳中继作为唯一插入点；对非信任口收到的带 Option 82 且 `giaddr=0` 的包丢弃 | 交换机透传客户端自带 Option 82 → 客户端伪造 `circuit-id` 跨端口/跨子网污染绑定或绕过每端口租约限制；上游再叠一层 append → 多个 Option 82 容器 |
| 3 | 回程一致性（可选加固） | 服务器/交换机回程报文里的 Option 82 与本地电路匹配（对应 dhcrelay `drop_agent_mismatches`） | 回程包被导向错误的接入端口；客户端收到别的电路应答 |
| 4 | Snooping 绑定表（snooping database） | 在监听 DORA/续租过程中记录 `MAC + IP + VLAN + 入端口 + 租约到期时间`，并**持久化**到非易失存储或同步备份 | 只存内存 → 交换机重启后绑定表清空，刚上线时合法流量若触发 DAI 会被大面积误杀；未持久化又不能等 DHCP 重分配时业务中断 |
| 5 | Dynamic ARP Inspection（DAI） | **必须先开启 DHCP Snooping 并已有绑定条目**；对非信任 ARP 检查发送方 IP 是否与绑定表 IP-MAC-端口一致 | 无绑定表的静态 IP 主机（服务器、打印机、管理口）未配静态 ARP 例外 → 正常 ARP 被 DAI 丢弃，表现为“只能出不能回”或内网间歇失联；未开 Option 82/信任边界 → 伪造绑定先在 DHCP 层混入，DAI 反而替攻击者的映射背书 |

另外三点跨层边界必须与 IPv6 区分：

- DHCP Snooping 与 DAI 都是 **IPv4/ARP 机制**。IPv6 的 SLAAC 和 RA 不经过 DHCPv4，邻居通告走 ICMPv6 NA，IPv4 防护开启后对 IPv6 RA 投毒毫无作用（见 [IPv6_ND与RA安全机制.md](IPv6_ND与RA安全机制.md) 第 8 节双栈差异）。
- **DHCP Snooping 管不住“已经合法拿到租约的主机发起的 IP 欺骗”以外的全部二层攻击**：非 DHCP 协议伪造（ARP 静态欺骗由 DAI 管，ICMPv6 RA 由 RA Guard 管）、未受控 Hub 串接在信任链路下游，都可能绕过单点策略。
- **静态地址与特殊终端是 DAI 最大误伤源**：无盘启动（PXE）、多网卡绑定（bonding/teaming MAC 变更）、IP 电话与 PC 串接在同一物理端口下挂不同 VLAN，都必须在策略设计阶段列明，而不能事后靠全网关闭 DAI 解决。

### 8. 配置样例拆解：ISC `dhcrelay` 调用参数与 `dhcpd.conf` 防御注释

下面块给出 `dhcrelay` 参数组合与服务器侧防 Rogue DHCP 的映射说明（命令与配置文本来自手册语义的组合样例，未在本机执行）：

```bash
# 在中继主机/接入网关上：只监听面向客户端的下游接口 eth1，向服务器侧接口 eth0 转发，
# -a 追加 Option 82（含 circuit-id），对已有 Option 82 采用 replace 而非 append，
# 配合 -m replace 清除上游残留选项，避免非信任口自带 Option 82 透传（ISC dhcrelay.8 第 266–274 行）。
dhcrelay -a -m replace -iu eth0 -id eth1 <SERVER_IP>

# 核对服务端主配置中的防御项（仅静态文本样例，实际生效以 named/dhcpd 配置校验为准）：
# 1) authoritative; 声明本服务器对该网段为权威 DHCP 服务器，遇到错误 DHCPNAK 外的非预期请求按权威逻辑处理；
# 2) 租约时长 default-lease-time 与 max-lease-time 不宜过长，缩短异常占用后的自然回收周期；
# 3) 若接入设备使用 Option 82 的 circuit-id 做分池/限速，在 dhcpd.conf 中用 option agent.circuit-id 匹配子网类或 pool 类，
#    不在服务器上自己编造 circuit-id 默认值（dhcp-options.5 第 1341–1343 行指出服务器侧一般不定义这些选项值）。
```

条件：`dhcrelay` 二进制与 `eth0`/`eth1` 命名仅为示意，生产替换为实际接口名与 `<SERVER_IP>`（文档示例用 `192.0.2.10`）；`-iu` 指定上游（到服务器）接口、`-id` 指定下游（到客户端）接口，对应手册第 247–264 行（可通过阅读 `dhcrelay.8` 核对 `-iu`/`-id` 与 `-i` 差异）。服务器必须能路由回中继的 `giaddr` 地址，否则 `dhcrelay` 发出请求也收不到回包（源码 `giaddr` 被设为入接口地址，`dhcrelay.c` 第 977–978 行）。
检测/噪声：`replace` 模式会抹掉可信下游二层网桥已经插入的 Option 82（RFC 3046 第 298–301 行允许桥只插选项不设 `giaddr`），若你的拓扑依赖桥插入的原始电路信息，全局 `replace` 会把它们清掉导致分池错误；改用 `append` 又会保留外层未知容器，因此应按物理拓扑信任边界选择模式并核对电路表。

### 9. 只读抓包与租约检查命令卡

本卡只包含被动抓包、读取租约文件和读取服务日志命令；不在生产网络执行任何主动 DHCP 报文发送。命令行字段在 `tcpdump`、`tshark` 不同大版本间有差异（如 Wireshark 旧版协议名 `bootp`、新版统一为 `dhcp`），过滤器或字段名执行前先以本机 `-Y` 帮助输出核对，差异处标 `写卡时核对`。

服务：DHCPv4 与 BOOTP 中继 ｜ 端口：67/udp（服务器与中继侧）、68/udp（客户端侧），自定义转发端口场景按实际 ｜ 动作：只读抓取 DHCPv4 交互与解析 Option 53/54/82，并读取本地 ISC 租约与日志核对分配状态 ｜ 工具：`tcpdump`、`tshark`（可选离线回放）、`grep`、`journalctl` ｜ 适用系统与版本：Linux 常见发行版，`tcpdump` 4.x、`tshark`/Wireshark 3.x–4.x、ISC DHCP `4.4.x` ｜ 前提：抓包接口已处于能收到目标广播/中继流量的位置（镜像口或中继本机接口）；读租约文件需文件读权限；无需向网络发送任何包 ｜ 占位符：`<IFACE>`、`<PCAP_FILE>`、`<LEASE_FILE>`、`<LOG_SINCE>`、`<UNIT_NAME>` ｜ 证据状态：文档核对
`tcpdump -i <IFACE> -nn -vv -s 0 'udp port 67 or udp port 68'`
条件：在授权镜像口、中继接口或本机接口做在线被动观测；端口过滤覆盖客户端广播与中继转发流量。
作用：`-nn` 不把 IP 解析成主机名、`-vv` 展开 BOOTP/DHCP 字段（含 Option 列表）、`-s 0` 抓全帧不截断 Option 82；默认终端逐包输出不写文件，不产生任何主动流量。
`tcpdump -i <IFACE> -nn -s 0 -w <PCAP_FILE> 'udp port 67 or udp port 68'`
条件：经授权需要留存证据到抓包文件时使用；`<PCAP_FILE>` 放在受控目录并确认磁盘空间充足（Ctrl+C 停止）。
作用：以 pcap 格式保存原始 DHCP/BOOTP 帧供离线复核 Option 82 子选项字节；写文件时标准输出通常无逐包文本属正常行为。
`tshark -r <PCAP_FILE> -Y 'bootp || dhcp' -T fields -e frame.time -e eth.src -e ip.src -e ip.dst -e _ws.col.Info`
条件：已安装 Wireshark 自带 `tshark`，对刚保存或既有 `<PCAP_FILE>` 做离线只读字段提取；新旧版本协议名过滤器 `dhcp`/`bootp` 兼容性「写卡时核对」。
作用：`-Y` 只显示 DHCP/BOOTP 帧，`-T fields` 按制表符分列输出时间、源 MAC、三层源/目的地址与摘要列（摘要里含 Discover/Offer/Request 与 Server ID 等概览）；不联网。
`tshark -r <PCAP_FILE> -Y 'udp.port == 67 || udp.port == 68' -V`
条件：单包量可控、需要逐字段核对 Option 82 内 Circuit ID / Remote ID 原始字节时使用；输出较长，建议配合 less 分页（管道 `| less` 为只读分页）。
作用：`-V` 打印完整协议树，能看到 Option 82 容器下各子选项的 Length 与 Value（tshark 子字段名随版本不同，如 `dhcp.option.agent_information_option` 或 `bootp.option.*`，以本机 `-V` 实际输出为准，「写卡时核对」）。
`grep -E '^lease |starts |ends |binding state |hardware ethernet |uid ' <LEASE_FILE>`
条件：本机运行 ISC DHCP 服务端且具备租约文件（默认常位于 `/var/lib/dhcp/dhcpd.leases`，以实际配置路径为准）读权限；仅静态读取，不用编辑器打开改写。
作用：按行抽取租约起止时间、`binding state`（`active`/`free`/`abandoned`）、MAC 与客户端标识，核对某 IP 当前是否被占用及租约何时到期（字段含义见 `dhcpd.leases.5` 第 209–218、260–266 行）。
`journalctl -u <UNIT_NAME> --since "<LOG_SINCE>" --no-pager | grep -iE 'dhcp|relay|option 82|giaddr|abandoned|POODEL|unknown lease'`
条件：DHCP 服务与中继以 systemd unit（如 `isc-dhcp-server`、`dhcrelay`，具体 unit 名按部署「写卡时核对」）运行；`<LOG_SINCE>` 形如 `2026-12-24 08:00:00` 或相对时间 `1 hour ago`。
作用：只读导出该时间窗内服务日志并筛出 DHCP/中继/租约相关行；用于把 `dhcpd` 的 `LEASEQUERY`/拒绝分配/未知租约记录与抓包时间对齐。ISC 手册未保证日志短语统一，最后一项 `POODEL` 之类非通用关键字若误筛出无关行可自行去掉，以 `dhcp|relay|giaddr` 宽筛后再人工判读。

- 预期输出与退出码（可迁移表述，非本机实测输出）：`tcpdump` 正常开始监听时向 stderr 打印接口链路类型与 `listening on ...`，中断后统计 `packets captured`/`packets received by filter`；正常 DORA 流可看到 `DHCP-Message Type 1 (Discover)` 与源 `0.0.0.0.68` 目的 `255.255.255.255.67` 的帧，以及带 `Server-Name`/`Server Identifier` 的 Reply 帧。`grep` 在租约文件无匹配行时 `rc=1`，有匹配 `rc=0`。`tshark` 文件不存在或过滤器语法不兼容时非零退出并打印 `tshark: ...` 错误到 stderr，据此改 `bootp`/`dhcp` 过滤器后重试。
- 不收录的主动命令：`dhcping`、`dhcpdump` 发包、自写 `scapy` 发 Offer/Discover 洪泛均不属于“只读检查”，刻意不放入本卡；若用于隔离实验室验证，另行参考专用实验规范。

## 检测观测与核对清单

- **关键观测信号（流量字段、日志字段与计数器）**
  - 原始帧/抓包字段：二层源 MAC 与 `chaddr` 是否一致（代理转发、中继或部分终端虚拟化下可合法不一致，需结合环境）、`xid` 与 DORA 四步的配对关系、Option 53 值（1–8）、Option 54 `server identifier`、Option 82 容器（子选项 1/2 的原始长度与值、是否出现两个 Option 82 容器、子选项总长度是否为 0 或超出包长）、`giaddr`、`ciaddr`、`hops`、`secs`（客户端已耗时，长耗时常伴随服务器无响应重试）、Option 51（租期）、Option 3（路由器）与 Option 6（DNS）内容是否与网段基线一致。
  - Zeek `dhcp.log` 关联（库内已归档说明 [原文.md](../../Zeek日志/Zeek地址分配/原文.md)）：日志含 `ts`、`uids`、`mac`、`host_name`、`msg_types`（消息类型数组）、`server_addr`、`assigned_ip`、`lease_time`（示例见该文件第 288–296 行）。官方说明明确指出：**`DHCPDISCOVER` 类尚无应答服务器的条目可能没有 `server_addr` 字段**，用 `jq` 聚合 `server_addr` 统计服务器时会出现 `null`（`原文.md` 第 387–418 行）。因此做“发现未授权 DHCP 服务器”规则时，不能只过滤 `server_addr != null`——`null` 的 Discover 是观察客户端发起侧，识别 Rogue 服务器应以 `msg_types` 含 Offer/Ack（类型值 2、5）的记录里 `server_addr`（服务器 IP）或回包源 MAC 是否属于授权服务器清单为准（字段精确定义在 `原文.md` 中，版本对应 Zeek 提交 `13366d62d5eff903623ccc9bd00491f438098b85`，CC-BY-4.0）。
  - ISC `dhcrelay` 侧计数器（[dhcrelay.c 第 63–72、930–934、1114–1118、1160 行](上游原文/isc-dhcp/relay/dhcrelay.c)）：`bogus_giaddr_drops`（回包目的 `giaddr` 不在可达接口上）、`missing_agent_option`、`drop_agent_mismatches` 相关丢弃、`corrupt_agent_options`。这些计数在源码中以全局变量维护，周期性/信号统计输出格式随构建版本不同，「写卡时核对」具体导出接口。
  - 交换机侧信号（概念级字段，厂商 MIB/日志关键字「写卡时核对」）：非信任端口收到的 DHCP 服务器报文丢弃计数、DHCP Snooping 绑定表容量/新增速率、DAI 因 `IP-MAC-port` 不匹配丢弃的 ARP 计数、同一入端口短时间绑定的不同 MAC 数与 `chaddr` 变化速率。
- **误报边界**
  1. **客户端单播续租缺 Option 82**：T1 RENEWING 单播包本就可能不携带 Option 82，ISC 服务端还会主动复用租约缓存中的 `agent_options`（`dhcp.c` 第 148–192 行），因此单播 `DHCPREQUEST` 无 Option 82 不能告警为 Option 82 伪造。
  2. **可信下游二层网桥插入 Option 82 而不设 `giaddr`**：RFC 3046 第 297–302 行明文允许可信下游桥追加选项而 `giaddr=0`，此时第一跳中继看到 `giaddr=0` 且带 Option 82 是合法设计，只有把它放在非信任电路上才会触发丢弃规则。
  3. **冗余 DHCP 服务器与 Failover**：企业网常部署主备两台以上合法 DHCP 服务器同时响应 DORA，客户端选其一并回 Option 54 指明选中对象，其余服务器的 Offer 随后无 Request——出现多个 `server_addr` 的 Offer 不等于其中一个是 Rogue，必须与授权服务器 IP/MAC 白名单比对。
  4. **Link Selection 改写 `giaddr`**：配置 `-U` 的中继会把 `giaddr` 改为 `-U` 接口地址而把选池子网放进子选项 5（RFC 3527、`dhcrelay.8` 第 276–290 行）；若检测规则机械要求“`giaddr` 必须等于 `yiaddr` 子网”，会把正常 Link Selection 误判为异常。
  5. **DORA 重传与断电批量上线**：停电恢复或大规模终端重启时 `secs` 递增、`xid` 重试、同端口多 MAC（IP 电话下挂 PC）都会短时放大包量，阈值告警应结合持续时间与授权 Option 82 电路数量，而非单分钟包数一票否决。
  6. **DaI/Snooping 表冷启动**：交换机重启后未持久化绑定表时大量正常 ARP 被 DAI 拦截是设计结果而非攻击；排障应看绑定表条目数和持久化恢复状态。
- **ATT&CK 映射**：涉及伪造网络配置/中间人位置（Adversary-in-the-Middle 与 Network Sniffing 相关方向）及网络资源消耗，但本卡未在线逐条核对 ATT&CK 当前版本 Technique ID，编号统一标记为 `写卡时核对`。可对接库内 [检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 的协议字段索引。
- **核对清单（新接入网段上线前逐项核对）**
  1. 接入端口默认是否全部为 DHCP 非信任口？只有通往授权 DHCP 服务器的端口（或受控中继上联）显式放行了服务器侧报文？
  2. 非信任端口是否丢弃客户端自带的 Option 82（或强制剥离/重写，避免多容器）？第一跳中继/交换机的信任口划分是否与物理布线一致？
  3. 若使用多层中继，是否核对 `giaddr`、Option 82 与 Link Selection（子选项 5）的实际组合，避免多套 `append` 叠加或 `-m replace` 误删桥插入选项？
  4. DAI 上线前：Snooping 绑定表是否已覆盖静态 IP/服务器/无盘终端例外并配置持久化？先在维护窗口观察 DAI 计数再切严格阻断（厂商观察模式名称「写卡时核对」）？
  5. 抓包传感器能否看到 UDP 67/68 的双向跨中继流量？若传感器只镜像接入口广播，能否识别 T1 单播续租不在视野内的解释差异？Zeek 规则是否区分了无 `server_addr` 的 Discover 记录与 Offer/Ack 记录？

## 来源与许可

- **自写部分**：本文正文、命令卡文本、配置示意块与核对清单为本项目原创补写，采用 MIT 许可。证据状态 `文档核对`：所有协议条款、选项值、源码分支和行号均基于下述固定来源核对，未实际运行 `dhcrelay`、`dhcpd`、抓包命令或交换机命令，运行期表现以授权隔离环境复测（`写卡时核对`）为准。
- **ISC DHCP 源码与手册**（取得时间 `2026-12-24`，Mozilla Public License 2.0，见 `上游原文/isc-dhcp/LICENSE`，**独立归档，不并入自写 MIT 内容**）：
  - 仓库 `https://github.com/isc-projects/dhcp`，固定 tag `v4_4_3`，提交 `33226f2d76b6b7a06df6b76abbb3526100f5ae2d`。归档文件：`includes/dhcp.h`、`common/dhcp-options.5`、`relay/dhcrelay.c`、`relay/dhcrelay.8`、`server/dhcp.c`、`server/dhcpd.leases.5` 与 `LICENSE`（位于 `上游原文/isc-dhcp/`）。适用条件：仅静态核对 DHCPv4 选项、中继 Option 82 策略与租约文件格式。
- **IETF RFC 官方 HTML 快照**（于 `2026-12-24` 用 `Invoke-WebRequest` 抓取自 `https://www.rfc-editor.org/rfc/` 对应页面，遵循 IETF Trust 版权与使用条款，**独立归档，不并入自写 MIT 内容**）：
  - 本目录归档：[RFC2131.html](上游原文/文档/RFC2131.html)（DHCP，Standards Track）、[RFC2132.html](上游原文/文档/RFC2132.html)（DHCP Options，Standards Track）、[RFC3046.html](上游原文/文档/RFC3046.html)（DHCP Relay Agent Information Option，Standards Track）、[RFC3527.html](上游原文/文档/RFC3527.html)（Link Selection sub-option，Standards Track）。各页面原始 URL 分别为 `https://www.rfc-editor.org/rfc/rfc2131.html`、`rfc2132.html`、`rfc3046.html`、`rfc3527.html`。
  - 未归档补充引用：RFC 2131 第 7 节提及的 DHCP 认证（RFC 3118）本次未下载归档；文中只在 RFC 2131/3527 原文提及处说明其存在，具体认证报文格式「写卡时核对」。
- **Zeek 官方文档引用**：库内已归档文件 [原文.md](../../Zeek日志/Zeek地址分配/原文.md)，原始地址 `https://raw.githubusercontent.com/zeek/zeek/13366d62d5eff903623ccc9bd00491f438098b85/doc/reference/logs/dhcp.rst`，固定提交 `13366d62d5eff903623ccc9bd00491f438098b85`，许可 CC-BY-4.0，取得日期见原文件末尾出处；本文仅引用其 `dhcp.log` 字段与 `server_addr` 为 null 的查询说明，不重复复制原件。
- **归档索引与校验**：完整出处、文件说明与 SHA-256 见 [上游原文 README](上游原文/README.md) 和 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。正式单文件均小于 5 MB，不含二进制、厂商私有固件或真实凭据。
- **仍未覆盖的缺口**：各品牌交换机 DHCP Snooping / Option 82 / DAI 的具体 CLI、MIB OID 与观察模式语法未归档（故正文只给规范级依赖矩阵）；RFC 3118 认证报文与 ISC DHCP 认证实现代码未归档；`tshark` 的 Option 82 子字段名在不同 Wireshark 大版本中的差异需在实机核对。
