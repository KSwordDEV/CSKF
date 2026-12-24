# VLAN 与 STP 保护机制（R-DEEP-110）

范围：梳理 802.1Q VLAN 标签与 Trunk/Access 边界、802.1D STP / 802.1w RSTP / 802.1s MSTP 的 BPDU 格式、端口角色与根桥选举状态机，以及 BPDU Guard、Root Guard、BPDU Filter 与端口级 MAC 控制（含 Linux bridge `guard`/`root_block`/`locked` 和 mstpd 对应实现）的配置拆解与误报边界。

安全边界：本页只用于隔离授权靶场、自建实验环境或自有设备的静态配置核查；不得在现网注入 BPDU/TCN、触发拓扑重选举或构造跨 VLAN 帧。IEEE 802.1Q/802.1D/802.1w/802.1s 标准全文受版权限制未归档，本文以 RFC 2674（Q-BRIDGE-MIB）、mstpd 源码、iproute2 手册与 Linux 内核网桥文档作为可逐行核对的公开依据；商业交换机具体命令名随厂商与版本而异，统一标注“写卡时核对”。

## 机制与材料拆解

### 1. 802.1Q VLAN 标签、Trunk/Access 与二层根因边界

- 标签位置与 TCI 字段：802.1Q 在源 MAC 与 EtherType 之间插入 4 字节标签（TPID `0x8100` 表示 802.1Q，`0x88a8` 对应 Provider Bridging 802.1ad Q-in-Q）。TCI 2 字节分为 `prio`（PCP，3 位）、`dei`（丢弃指示，1 位）与 `vlan`（VID，12 位）。Scapy [l2.py](上游原文/scapy/scapy/layers/l2.py) `Dot1Q` 类（第 409–415 行）字段为 `BitField("prio", 0, 3)`（第 412 行）、`dei`（1 位，替代早期版本字段名）与 `BitField("vlan", 1, 12)`（第 414 行）及内层 `type` EtherType。12 位 VID 理论范围 0–4095，其中 0 表示仅携带优先级、4095 保留不可用；mstpd 对应常量 `MAX_VID 4094`（[mstp.h](上游原文/mstpd/mstp.h) 第 50 行）。
- 管理对象与入口过滤：RFC 2674 Q-BRIDGE-MIB（[RFC2674.html](上游原文/文档/RFC2674.html)）定义 `dot1qVlanIndex`（第 573 行）、`dot1qPvid`（第 592 行）、`dot1qPortAcceptableFrameTypes`（第 593–595 行）与 `dot1qIngressFiltering`（第 428 行）；这说明标准模型中“PVID 归属 + 可接受帧类型（仅 untagged 或 tag/untagged 皆收）+ 入口 VLAN 过滤”是独立配置项，未开入口过滤的 Hybrid/混合端口可能接受本不应进入该口的带标签帧。
- Linux 上的 VLAN 设备与桥接 VLAN 配置（[ip-link.8.in](上游原文/iproute2/man/man8/ip-link.8.in)、[bridge.8](上游原文/iproute2/man/man8/bridge.8)）：
  - `ip link ... type vlan` 参数：`protocol`（`802.1q` 或 `802.1ad`，第 540–572 行）与 `id`（第 574–575 行，注意手册提示前导 `0`/`0x` 会按八进制/十六进制解析）。`reorder_hdr` 默认开启时 VLAN 标签延后插入/提前剥离，手册明确指出“it might be confusing for packet capture as the VLAN header does [not appear]”（第 583–590 行），可用 `ethtool -k <PHY_DEV>` 查 `tx-vlan-offload` 核对（第 593–602 行）。**这就是主机抓包看不到 802.1Q 标签的常见假阴性根因**。
  - Linux 桥 VLAN 过滤（`bridge.8` 第 1366–1372 行）：`pvid` 表示入口 PVID（“Any untagged frames will be assigned to this VLAN”，第 1367–1368 行），`untagged` 表示出口不带标签（第 1371–1372 行）；带标签入站帧若 VID 不在端口允许列表或被本征 VLAN 处理规则放行，隔离口径即与实际转发口径不一致。
- 二层越界的根因（与分段绕过的关系，交叉链接 [网络分段绕过与IPv6（R-AUDIT-36）](../分段绕过与IPv6/README.md) 第 4 节）：
  - Trunk 允许 VLAN 列表过宽（例如 trunk 放行了业务隔离 VLAN 或管理 VLAN）且本征 VLAN（Native VLAN/PVID）两端不一致：无标签帧被归入不同 VLAN，或一端带标签帧在另一端被按 PVID 重映射。
  - 接入端口误配为 trunk/hybrid，或开启了自动 trunk 协商（厂商专有协议如 DTP，具体行为写卡时核对），使原本只应归属单一 VLAN 的主机端口参与 trunk 标签转发。
  - 依赖“不同 VLAN”作为安全边界时忽略同交换机跨端口二层转发：VLAN 只划分广播域，不天然提供交换芯片内部的访问控制（VLAN ACL/隔离端口 PVLAN 未配置时，属于同一广播域或共用桥设备的端口之间仍可二层互通）；叠加 IPv6 link-local/SLAAC 后，隔离规则只写 IPv4 的 ACL 在二层或三层都会被绕过。

### 2. STP/RSTP/MSTP BPDU 格式与线上编码核对

- BPDU 链路与 LLC 封装：标准生成树 BPDU 目的 MAC 属于链路本地保留组 `01:80:C2:00:00:00`（内核文档 [Linux-bridge.html](上游原文/文档/Linux-bridge.html) 第 352–354 行说明网桥 STP 组地址形如 `01:80:C2:00:00:0X`，`X` 在 `[0, 4..f]`，X=0 即生成树组地址）；通过 IEEE 802.2 LLC 传输，Scapy `bind_layers(LLC, STP, dsap=66, ssap=66, ctrl=3)`（[l2.py](上游原文/scapy/scapy/layers/l2.py) 第 810 行）表明 DSAP/SSAP 均为 `66`（`0x42`）、`ctrl=3`。另有 PVST+ 等厂商私有封装使用 SNAP `code=267`（第 817 行）——用只匹配 `dst 01:80:c2:00:00:00` 的抓包过滤会漏掉厂商私有生成树 VLAN BPDU。
- 协议版本与 BPDU 类型（[mstp.h](上游原文/mstpd/mstp.h) 第 206–216 行）：
  - `protocol_version_t`：`protoSTP = 0`（802.1D legacy）、`protoRSTP = 2`（802.1w）、`protoMSTP = 3`（802.1s）。
  - `bpduType_t`：`bpduTypeConfig = 0`（Configuration BPDU）、`bpduTypeRST = 2`（RST BPDU）、`bpduTypeTCN = 128`（0x80，Topology Change Notification BPDU）。
- mstpd 紧凑 BPDU 结构（`mstp.h` 第 129–167 行，`__attribute__((packed))`）：
  - 头部固定 `protocolIdentifier`（`__be16`，Spanning Tree BPDU 恒为 0，第 131–132 行）、`protocolVersion`、`bpduType`、`flags`（第 137–142 行）。
  - 主字段依次为 `cistRootID`（8 字节桥标识）、`cistExtRootPathCost`（`__be32`）、`cistRRootID`（8 字节 MST 区域根桥 ID，兼容传统布局位置）、`cistPortID`（`__be16`）、`MessageAge[2]`、`MaxAge[2]`、`HelloTime[2]`、`ForwardDelay[2]`（4 个 2 字节计时器字段，第 143–150 行）。
  - 长度分界宏（第 162–167 行）：TCN BPDU 到 `flags` 前为止（4 字节）；Configuration BPDU 到 `version1_len` 前为止（35 字节）；RST BPDU 到 `version3_len` 前为止（36 字节）；MST BPDU 在固定部分（`mstConfigurationIdentifier` + CIST 内部根路径开销 4B + `cistBridgeID` 8B + `cistRemainingHops` 1B）之后挂最多 64 个 MSTI Configuration Message（`MAX_STANDARD_MSTIS 64`，第 55 行，注释明确“CIST not counted”）。
  - MSTI 配置消息结构 `msti_configuration_message_t`（第 125–127 行附近）含 `portIdentifierPriority`、`remainingHops` 与标志位字段；配置标识 `mst_configuration_identifier_t`（第 81–93 行）由 `selector`（恒 0）、32 字节 `configuration_name`、2 字节 `revision_level`、16 字节 `configuration_digest` 组成。
  - **注意字段编码差异**：mstpd 用 2 字节原始计时器数组（`__u8 [2]`），而 Scapy `STP` 类（[l2.py](上游原文/scapy/scapy/layers/l2.py) 第 453–468 行）用 `BCDFloatField("age", 1)`、`BCDFloatField("maxage", 20)`、`BCDFloatField("hellotime", 2)` 等 BCD 浮点字段建模，且 `rootid`/`bridgeid` 拆成 `ShortField`（优先级部分）+ MAC 字段（`rootmac`/`bridgemac` 在第 459–463 行之间），`pathcost` 为 `IntField`（第 461 行）。阅读抓包时注意 Scapy 默认解析值不等于链路上真实秒数（BCDFloat 的 1/16 秒刻度换算由字段类型处理）。
- flags 字节位偏移与角色编码（`mstp.h` 第 196–202、218–233 行）：
  - 位偏移：`offsetTc = 0`（TC）、`offsetProposal = 1`（Proposal）、`offsetRole = 2` 与 `offsetRole1 = 3`（两位 Role 字段，提取宏 `BPDU_FLAGS_ROLE_GET(flags) = ((flags) >> 2) & 3`，第 233 行）、`offsetLearnig = 4`（Learning，宏名源码拼写如此）、`offsetForwarding = 5`（Forwarding）、`offsetAgreement = 6`（Agreement）、`offsetTcAck = 7`（TC Ack）。
  - 线上两位 Role 值（`port_encoded_role_t`）：`encodedRoleMaster = 0`（仅 MSTP 实例内 Master 角色编码）、`encodedRoleAlternateBackup = 1`（Alternate 与 Backup 在 flags 中合并编码，由端口角色上下文区分）、`encodedRoleRoot = 2`、`encodedRoleDesignated = 3`。
  - MSTI Configuration Message 的标志位 bit 7 复用为 `offsetMaster`（宏 `#define offsetMaster offsetTcAck`，第 228–229 行）——**在 MSTI 消息里 bit 7 是 Master 标志，不是 TC Ack**，按 RSTP flags 直接解读会误判。

### 3. 根桥选举、端口角色与状态机

- 桥标识与选举向量：`bridge_identifier_t`（`mstp.h` 第 61–69 行）由 2 字节 `priority` 与 6 字节 `mac_address` 组成；优先级宏 `GET_PRIORITY_FROM_IDENTIFIER` 只取首字节高 4 位（`& 0xF0`，第 74 行），`SET_PRIORITY_IN_IDENTIFIER` 保留低 4 位（Extended System ID，用于承载 VLAN ID/MSTID 映射上下文，第 75–79 行）。`mstpctl` 的 `settreeprio` 参数范围因此是 `0-15`（`ctl_main.c` 第 2247–2249 行），实际线上桥优先级高字节为该数值左移 4 位。桥优先级数值小者优先，相同则比桥 MAC 小者胜，最小者为根桥。
- 端口角色与内部信息状态：`port_role_t` 六种角色（`mstp.h` 第 186–194 行）：`roleDisabled`、`roleRoot`（到根桥最佳路径端口）、`roleDesignated`（某网段向根桥转发方向的指定端口）、`roleAlternate`（备份路径到根的替代口）、`roleBackup`（指定端口备份口）、`roleMaster`（MSTP 区域通往区域根的 Master 口）。端口信息状态 `port_info_t`（第 169–176 行）分 `OtherInfo`、`SuperiorDesignatedInfo`（优于本端，触发重新计算根/角色）、`RepeatedDesignatedInfo`、`InferiorDesignatedInfo`、`InferiorRootAlternateInfo`，来源分 `ioDisabled`/`ioMine`/`ioAged`/`ioReceived`（第 178–184 行）。
- 端口运行状态（Linux 内核网桥 `IFLA_BRPORT_STATE`，[Linux-bridge.html](上游原文/文档/Linux-bridge.html) 第 487–503 行）：
  - `0`：`DISABLED`——文档明确“Make this port completely inactive for STP. This is also called BPDU filter ... **The traffic forwarding is also stopped on this port**”（第 490–493 行）。也就是说内核 `state 0` 的 BPDU filter 命名同时停掉了业务转发，语义比 mstpd 的 `bpduFilterPort` 更重（见第 5 节对比表）。
  - `1`：`LISTENING`（只听 BPDU，丢弃其他数据帧，第 494–496 行）；`2`：`LEARNING`（仅更新 MAC 地址表，不转发用户数据，第 497–499 行）；`3`：`FORWARDING`（完全活动，第 500 行）；`4`：`BLOCKING`（选举期间仅处理 STP BPDU，第 501–503 行）。
- 计时器与 RSTP 快速收敛：传统 STP 从 Blocking/Listening 到 Forwarding 需依次经过 Listening 与 Learning 各一个 Forward Delay（默认 15 s 级，Legacy MaxAge 20 s、Hello 2 s 见 Scapy 字段默认值）。RSTP/MSTP 通过 Proposal/Agreement 握手（flags bit 1/bit 6）和边缘端口（Edge/PortFast 类机制）快速进入 Forwarding；若 RSTP/MSTP 端口收到 legacy STP BPDU，或网络中混有不支持 Proposal/Agreement 的设备，mstpd 默认 `br->ForceProtocolVersion = protoRSTP`（[mstp.c](上游原文/mstpd/mstp.c) 第 248 行），需要显式开启 MSTP 模式。`mstpctl` 提供 `portmcheck`（`ctl_main.c` 第 2265–2266 行：“Try to get back from STP to rapid (RSTP/MSTP) mode”）用于手动触发从 STP 模式迁回快速模式。
- MSTP 区域一致性：只有 `configuration_name`、`revision_level` 与 VLAN-to-MSTI 映射摘要（`configuration_digest`）全部一致的桥才属于同一 MST 区域（`mstp.h` 第 83–93 行，摘要 16 字节对应 MD5 输出长度）。**摘要只是配置一致性指纹，不是防伪造的身份认证**：区域名/修订号被改或映射表不一致会导致边界端口把不同 MSTI 拓扑混算。映射配置对应 `mstpctl` 的 `setvid2fid`/`setfid2mstid` 类命令（`ctl_main.c` 第 2225–2227 行可见 `<mstid>:<FIDs List>` 的 FID-to-MSTID 分配格式）。
- 全网定时器与版本范围（`ctl_main.c` 第 2228–2241 行）：`setmaxage` 范围 6–40、`setfdelay` 4–30、`setmaxhops` 6–40（MSTP 以剩余跳数 `cistRemainingHops`/`remainingHops` 限制区域传播，代替逐跳 MaxAge 老化）、`sethello` 1–10、`setforcevers {mstp|rstp|stp}`、`settxholdcount` 1–10。

### 4. BPDU 接收处理链与三种“保护/过滤”机制的源码差异

mstpd 的接收入口 `MSTP_IN_rx_bpdu(port_t *prt, bpdu_t *bpdu, int size)`（[mstp.c](上游原文/mstpd/mstp.c) 第 564 行起）按固定顺序处理，顺序本身就是安全语义：

1. BPDU Guard 优先于一切过滤与校验（第 571–578 行）：先执行 `++(prt->num_rx_bpdu)`（第 569 行计数），随后 `if(prt->BpduGuardPort)` → 置 `prt->BpduGuardError = true`，打印 `"Received BPDU on BPDU Guarded Port - Port Down"`，调用 `MSTP_OUT_shutdown_port(prt)` 关闭端口并 `return`。默认 `prt->BpduGuardPort = false`（`mstp.c` 第 290 行）。**任何收到的一个 BPDU（哪怕校验失败或伪造的畸形 BPDU）都会触发端口关闭**，这是接入边缘口防私接交换机的核心保护。
2. BPDU Filter 仅丢弃并计数，不关闭端口（第 580–586 行）：`if(prt->bpduFilterPort)` → 打印 `"Received BPDU on BPDU Filtered Port - discarded"`，自增 `num_rx_bpdu_filtered` 后直接返回。用户流量继续按现有桥状态转发——如果误在真实交换机互联口开启 BPDU Filter，对端发来的拓扑信息被静默吃掉，极易形成二层环路或隐藏双主拓扑。
3. 桥开关与上一帧未处理保护（第 588–598 行）：`!br->bridgeEnabled` 直接忽略；若 `prt->rcvdBpdu` 仍为真则打印 `"Port hasn't processed previous BPDU"` 丢弃新帧（说明端口 BPDU 处理队列积压或用户态守护未及时消费）。
4. 第 14.4 条 BPDU 校验（第 600–615 行起）：首先检查 `TCN_BPDU_SIZE > size` 或 `bpdu->protocolIdentifier != 0`，失败跳 `bpdu_validation_failed` 打印 `"BPDU validation failed"` 丢弃（第 601–606 行）；随后 `switch(bpdu->bpduType)` 分支校验 TCN（并把 `protocolVersion` 置为 `protoSTP`，第 612 行）、Config 与 RST/MST BPDU 的长度和版本字段合法性（完整校验延续至第 672 行，含 `version3_len` 与 MSTI 消息边界核对）。
5. Root Guard（mstpd 对应 `restrictedRole`）：在根端口优先级向量计算处生效（`mstp.c` 第 2612–2627 行）：`FOREACH_PTP_IN_TREE` 遍历端口时条件为 `if((ioReceived == ptp->infoIs) && !prt->restrictedRole && cmp(ptp->portPriority.DesignatedBridgeID, !=, tree->BridgeIdentifier))`（第 2624–2626 行）——**带 `restrictedRole` 的端口即使有信息可更新也不参与根端口优先级向量竞争，因此无法被选为 Root Port**；默认值为 `false`（`mstp.c` 第 285 行，注释引用 13.25.14 条）。配置变更在 `mstp.c` 第 1145–1148 行同步 `prt->restrictedRole = cfg->restricted_role`。注意与 BPDU Guard 的区别：Root Guard **不关端口**，只限制其根端口候选资格，避免边缘/下联接入设备宣布自己为根桥把全网流量引向低带宽或攻击者路径；同时另有独立的 `restricted_tcn` 配置（`cmd_setportrestrtcn`，`ctl_main.c` 第 1642–1650 行）限制传播收到的 TCN，二者不要混为一谈。

### 5. 保护机制配置拆解与横向对照

`mstpctl` 子命令表与处理器（[ctl_main.c](上游原文/mstpd/ctl_main.c) 第 1631–1665、2232–2281 行）核实的关键字：

```sh
# mstpd 桥与端口保护配置结构示意（子命令名与取值来自 mstpd/ctl_main.c 子命令表；在授权实验网桥 <BRIDGE_NAME> 上执行）
mstpctl setforcevers <BRIDGE_NAME> mstp
mstpctl settreeprio <BRIDGE_NAME> 0 <BRIDGE_PRIORITY_0_15>
mstpctl setportadminedge <BRIDGE_NAME> <PORT_NAME> yes
mstpctl setbpduguard <BRIDGE_NAME> <PORT_NAME> yes
mstpctl setportrestrrole <BRIDGE_NAME> <PORT_NAME> yes
mstpctl setportrestrtcn <BRIDGE_NAME> <PORT_NAME> yes
```

条件：仅在自有或授权实验 mstpd 实例（`<BRIDGE_NAME>`、`<PORT_NAME>`、`<BRIDGE_PRIORITY_0_15>` 为占位符）静态核对或受控验证；`settreeprio` 的优先级取值须为 0–15（`ctl_main.c` 第 2247–2249 行）。
检测/噪声：`setforcevers` 或桥优先级改变会触发拓扑重算与 TC 状态变化；`setbpduguard` 开启后端口一旦收到任何 BPDU 即关闭（`mstp.c` 第 571–576 行），应只对终端接入口开启，绝不能对合法级联口开启。

- `mstpctl` 子命令精确映射（均出自 `ctl_main.c` 子命令表）：
  - `setbpduguard <bridge> <port> {yes|no}`（第 2267–2268 行）→ 处理函数 `cmd_setportbpduguard` 写入 `bpdu_guard_port`（第 1653–1661 行）。
  - `setportrestrrole <bridge> <port> {yes|no}`（第 2260–2261 行，“Restrict port ability to take Root role”）→ `cmd_setportrestrrole` 写入 `restricted_role`（第 1631–1639 行）。
  - `setportrestrtcn <bridge> <port> {yes|no}`（第 2262–2264 行）→ 写入 `restricted_tcn`（第 1642–1650 行）。
  - `setportbpdufilter <bridge> <port> {yes|no}`（第 2280–2281 行）→ 设置 `bpduFilterPort`（与 `bpduFilterPort` 标志对应，静默丢弃 BPDU）。
  - `setportadminedge {yes|no}`（第 2254–2255 行）与 `setportautoedge`（第 2256–2257 行）→ 控制边缘端口属性；边缘属性常与 BPDU Guard 联动，但在 mstpd 里是两个独立字段，开启 adminedge 不自动等于开启 `BpduGuardPort`（`mstp.c` 第 571 行单独检查 `BpduGuardPort`）。

Linux 软件网桥的原生配置（[bridge.8](上游原文/iproute2/man/man8/bridge.8)、[Linux-bridge.html](上游原文/文档/Linux-bridge.html)）：

```sh
# Linux bridge VLAN 与端口保护配置结构示意（参数来自 bridge.8 手册；<BRIDGE_DEV>、<IFACE>、<VLAN_ID> 为占位符）
bridge vlan add dev <IFACE> vid <VLAN_ID> pvid untagged
ip link set dev <IFACE> type bridge_slave guard on
ip link set dev <IFACE> type bridge_slave root_block on
bridge link set dev <IFACE> guard on root_block on
bridge vlan show dev <IFACE>
bridge link show dev <IFACE>
```

条件：仅在本机自有桥或授权实验桥核对；Linux bridge `vlan_filtering`（VLAN 感知模式）须在网桥级别开启后才按 `pvid`/`untagged` 过滤，启用变更属写操作，本文只做语法与语义对照（手册行号见下）。
检测/噪声：`guard on` 触发后端口被禁用，恢复方式为链路 down/up 或 detach/reattach（`bridge.8` 第 531–535 行给出 `ip link set dev eth0 down; ip link set dev eth0 up` 示例）；若在生产链路上误操作会产生真实断链。

- 参数语义逐项核对：
  - `guard on`（`bridge.8` 第 521–535 行；内核属性 `IFLA_BRPORT_GUARD` 见 `Linux-bridge.html` 第 513–519 行）：开启后收到 STP BPDU 会禁用桥端口（“disabling the bridge port if a STP BPDU packet is received”），等价于 Linux bridge 原生 BPDU Guard。默认 off（第 522–523 行）。恢复条件：link down 或 removed and reattached（第 531–532 行）——手册未给出自动超时恢复，商业交换机 auto-recovery 定时恢复策略写卡时核对。
  - `root_block on`（`bridge.8` 第 552–559 行；内核属性 `IFLA_BRPORT_PROTECT` 见 `Linux-bridge.html` 第 521–526 行）：对应 root port guard / Root Guard，原文：“Controls whether a given port is allowed to become root port or not. Only used when STP is enabled on the bridge”（第 553–554 行）——**内核 STP 未启用时该标志不参与工作**，且这是允许成为根端口的反向逻辑（protect 端口不被选为根端口）。
  - `bridge vlan add` 的 `pvid` 与 `untagged`（`bridge.8` 第 1366–1372 行）：`pvid` 把无标签入站帧归入该 VID，`untagged` 让出口帧去掉标签；二者是独立标志，只有 `pvid` 不设 `untagged` 时出口仍可带标签，反之亦然。`bridge.8` 第 470–473 行还说明端口 `priority` 为 0–255 无符号 8 位数（软件桥 `bridge link` 的端口优先级接口与 MSTP 0–15 标度不同）。
  - `locked` 与 `mab`（`bridge.8` 第 685–710 行）——这是 Linux 网桥侧接近端口安全准入的原生机制，但**不是传统交换机 sticky 端口安全**：
    - `locked on`：未命中指向本端口的 FDB 表项的非链路本地帧全部丢弃（第 686–688 行）；典型用途是 802.1X，先放行 EAPOL 链路本地帧完成认证，再由用户态认证器安装对应 FDB 表项（第 688–691 行）。当 locked 端口同时开启 learning 时需开启网桥 `no_linklocal_learn`，防止从 EAPOL 帧学习源 MAC（第 692–695 行）。
    - `mab on`：MAC Authentication Bypass，只能开在同时满足 `locked` 且 learning 开启的端口（第 699–700 行）；学到 FDB 表项带 `locked` 标志位，用户态可将其替换并清除 `locked` 标志完成授权（第 701–705 行）。带 `locked` 标志的表项可以漫游到未加锁（已授权）端口并清除标志，但表项**不能漫游进入加锁端口**（第 705–708 行），以免未认证主机抢占已认证主机位置。
    - 与传统 sticky 对比：`bridge.8` 第 830–831 行 FDB 条目的 `sticky` 含义是“this entry will not change its port due to learning”（表项不因学习而换端口），但没有“每端口最大 MAC 数”的统一内置参数；传统 `switchport port-security maximum` / `violation restrict|protect|shutdown` 属厂商交换机实现，写卡时核对。商业网络开启 sticky 时要把网关虚拟 MAC（见 [VRRP与HSRP首跳冗余机制](../路由协议安全/VRRP与HSRP首跳冗余机制.md)）与主机漂移边界一起纳入静态规划，否则冗余切换会撞 sticky 表项限制。

### 6. 保护机制差异速查表

| 机制（实现来源） | 收到 BPDU 的动作 | 是否停业务端口 | 阻止对象/风险 | 常见误用后果 |
| --- | --- | --- | --- | --- |
| mstpd `BpduGuardPort`（`mstp.c:571–577`） | 置 `BpduGuardError` 并 `MSTP_OUT_shutdown_port` | 是（关闭端口） | 边缘口收到任何生成树信息、拓扑篡改、私接环路 | 开启到合法交换机级联口即全网断链 |
| mstpd `bpduFilterPort`（`mstp.c:580–585`） | 静默丢弃并增 `num_rx_bpdu_filtered` | 否（继续转发用户帧） | 忽略端口 BPDU（软过滤） | 级联口漏掉对端拓扑通告，引发二层环路 |
| Linux bridge `guard on`（`bridge.8:521–535`） | 禁用桥端口，link down/up 或 detach/reattach 恢复 | 是 | 与 mstpd BPDU Guard 同类，原生软桥行为 | 误以为有自动超时恢复而忽略运维恢复流程 |
| mstpd `restrictedRole` / `setportrestrrole`（`mstp.c:2624`） | 根优先级向量计算跳过该端口 | 否 | 防止端口被选为根端口（Root Guard） | 误以为会关闭端口；下游若真接故障交换机仍会丢包 |
| Linux bridge `root_block on`（`bridge.8:552–559`） | 不参与根端口选举 | 否 | Root Guard（仅内核 STP 开启时生效） | 桥未开 STP 时误以为 root_block 能兜底拓扑 |
| `restricted_tcn` / `setportrestrtcn`（`ctl_main.c:1642–1650`） | 不传播该端口收到的 TCN | 否 | 限制拓扑变更通知扩散范围 | 过度限制 TCN 导致全网 MAC 表老化时间被拖长 |
| 内核 STP 端口状态 `0`（`Linux-bridge.html:490–493`） | 完全停用端口 STP（也叫 BPDU filter） | **是**（停止转发流量） | 彻底停用接口 STP 并停业务 | 把内核 `state 0` 当成 mstpd BPDU Filter 使用 |
| `locked`/`mab`（`bridge.8:685–710`） | 不直接针对 BPDU | 仅按 FDB 匹配放行非链路本地帧 | 未认证 MAC 接入、未授权帧转发 | 忘配 `no_linklocal_learn` 导致 EAPOL 源 MAC 被学习污染 |

## 检测观测与核对清单

- 协议信号：
  - 非预期端口收到任何 BPDU：LLC DSAP/SSAP `0x42` 且目的 `01:80:C2:00:00:00`（或厂商 PVST SNAP `code=267`），源 MAC 不在已登记交换机端口清单；BPDU Guard 端口出现 `BpduGuardError`。
  - 根桥身份变化：Configuration/RST/MST BPDU 的 `Root Identifier`（优先级+MAC）发生变化，新根桥 MAC 非核心交换机资产清单成员；某端口收到优于本桥根信息的 BPDU（`SuperiorDesignatedInfo`）或在设为边缘/adminedge 的端口收到 BPDU。
  - 优先级与计时器异常：BPDU `Bridge ID` 优先级极小（如线上高字节 `0x00`/`0x10` 对应 `settreeprio` 0/1 级）挑战核心根桥；`protocolVersion` 在 0（STP）与 2/3（RSTP/MSTP）间频繁切换；`HelloTime`、`MaxAge`、`ForwardDelay` 偏离基线；MST 配置 `configuration_name`/`revision_level`/`configuration_digest` 与区域基线不符（产生大量区域边界端口）。
  - 拓扑变更风暴：`TC` 位或 `TCN BPDU`（`bpduType=0x80`）速率突增、TC Ack 比例异常；用户态 mstpd 日志 `"Port hasn't processed previous BPDU"`（`mstp.c` 第 596 行）或 `"BPDU validation failed"`（第 604 行）出现频次升高。
  - 端口保护触发：mstpd 日志 `"Received BPDU on BPDU Guarded Port - Port Down"`（`mstp.c` 第 575 行）或 `"Received BPDU on BPDU Filtered Port - discarded"`（第 583 行）；Linux 桥 `IFLA_BRPORT_GUARD` 触发端口 down；接入端口 VLAN/PVID 或 trunk allowed 列表配置变更（交换机配置审计 diff）。
- 日志与事件字段（字段名随设备而异，写卡时按设备 SIEM 解析模板核对）：
  - 设备侧字段：`device_id`、`interface`（源端口名/索引）、`port_role`（Designated/Root/Alternate/Backup/Master）、`bpdu_guard` / `bpdu_guard_error`、`root_guard`/`restricted_role`、`bpdu_filter` 计数器、`stp_mode`（stp/rstp/mstp）、`vlan_id`/`pvid`/`native_vlan`/`allowed_vlans`、`root_bridge_id`（priority+mac）、`bridge_id`、`mac_flap` 计数与新旧端口。
  - 链路镜像/流量字段：`frame.len`、`eth.dst`、`llc.dsap`/`llc.ssap`、`dot1q.vlan`、`stp.protocol_version`、`stp.bpdu_type`、`stp.root_hw`/`stp.root_priority`、`stp.bridge_hw`/`stp.bridge_priority`、`stp.flags`（tc/proposal/role/agreement/tc_ack）。
- 误报边界：
  - 新接入或替换合法汇聚/接入交换机未先加白名单、计划内链路割接与 STP 模式迁移（legacy STP 设备接入导致 RSTP 端口迁移检查触发）都会产生正常拓扑变化；关联变更工单与端口资产类型排除。
  - 边缘终端端口收到 BPDU 也可能是员工私接小型无网管交换机/扩展坞——BPDU Guard 关闭端口本身是保护动作生效，不应把“BPDU Guard 告警”简单降噪忽略，而应定位私接设备并复核物理端口连接。
  - 在 Linux 主机侧抓包因 `reorder_hdr`/硬件卸载（`tx-vlan-offload`）看不到 802.1Q 头，或在镜像口只看到单向流量，会误判“无 VLAN 跨段/无环路”，应以交换机控制面 VLAN 表、FDB 表和双向镜像交叉验证。
  - mstpd 默认 `ForceProtocolVersion` 为 RSTP（`mstp.c:248`），若运维以为默认就是 MSTP 而直接对 Cisco 等 MSTP 区域组网，协议版本不匹配本身就会制造边界状态抖动——先核对版本模式再下结论。
- 关联阅读：[VXLAN与EVPN控制面机制](VXLAN与EVPN控制面机制.md)（叠加网络的二层泛洪边界）、[MPLS_SRv6与链路发现协议](MPLS_SRv6与链路发现协议.md)（链路发现与聚合协议面）、[网络分段绕过与IPv6（R-AUDIT-36）](../分段绕过与IPv6/README.md)（VLAN/Trunk 与 IPv6 双栈隔离绕过）。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 商业交换机配置拆解与蓝队基线补充（B-DEEP-084）

本节补前文的 Cisco IOS/IOS-XE 与 Junos 具体配置模板、Root Guard 部署方向约束、端口安全（Port Security）三模式差异及告警规则方向。所有写配置命令仅作配置拆解，执行前必须走变更授权；只读核对命令可直接用于现场。

### 1. Cisco IOS / IOS-XE：PVST+/Rapid-PVST 与保护基线

```cisco
! ---- 全局：STP 模式与根桥定位（数值为合成示例，按 VLAN 规划替换） ----
spanning-tree mode rapid-pvst               ! 或 mst（多实例映射下所有设备配置名称/修订号/VLAN映射必须一致）
spanning-tree vlan 10,20 priority 4096      ! 主根桥 priority 必须取 4096 倍数；备根桥设 8192；接入口保持 32768 或更高
spanning-tree portfast bpduguard default    ! 所有启用 portfast 的边缘端口自动获得 BPDU Guard

! ---- 指向不可信下游或非规划根方向的边界口：Root Guard（不用 BPDU Guard） ----
interface TenGigabitEthernet1/0/1
 description Boundary-downstream-no-root
 switchport mode trunk
 switchport trunk native vlan 999          ! 两端 Native VLAN 必须一致；生产避免使用 VLAN 1 作 native
 switchport trunk allowed vlan 10,20       ! 显式允许列表，禁用 trunk allowed vlan all 带来的无审批扩散
 spanning-tree guard root                  ! 收到更优根 BPDU 时端口进入 root-inconsistent（不物理 err-disable）

! ---- 终端接入边缘口：PortFast + BPDU Guard + Port Security ----
interface GigabitEthernet1/0/5
 description Endpoint-access
 switchport mode access                    ! 固定 access，关闭 DTP 自动协商（部分平台另配 switchport nonegotiate）
 switchport access vlan 10
 spanning-tree portfast
 spanning-tree bpduguard enable            ! 接口级开启，优先级高于未配置全局 default 的情况
 switchport port-security
 switchport port-security maximum 2        ! IP 电话 + PC 场景示例；纯单终端可设 1
 switchport port-security violation restrict  ! restrict=丢包+计数+Syslog；protect=只静默丢包；shutdown=端口关闭
 switchport port-security mac-address sticky ! sticky MAC 写入 running-config（开启后配置变更需纳入配置审计）
```

条件：仅在已获授权且完成配置评审的设备副本或隔离交换机上应用；`maximum`、`allowed vlan`、`native vlan` 与根桥 `priority` 必须与现网设计一致；不要在 Trunk 上联口配 `portfast` 或 `bpduguard`。
检测/噪声：开启 `port-security mac-address sticky` 会把学习到的 MAC 静态写入运行配置，导致 running-config 与启动配置（startup-config）出现差异；如果运维只 `copy run start` 而不审计，后续新接终端换机时容易触发 sticky 超限。Root Guard 配错方向（配到合法根桥方向的上联口上）会把上联口卡在 `root-inconsistent`，部署后必须立即用下方只读命令核对端口角色。

Root Guard 部署方向速记：**配在“绝不允许对端当根桥”的端口上**（例如核心/汇聚朝向下游接入边界、受保护区域朝向下联非信任交换域的端口）；**不要**配在“本交换机正常需要朝向根桥成为 Root Port”的上联口上。若接入层需要在接入口防终端伪造根桥，靠边缘口 BPDU Guard 而不是 Root Guard。

### 2. Junos：RSTP/MSTP 保护配置对照

```text
# 在配置副本或配置评审中核对；执行变更需授权维护窗口
protocols {
    rstp {
        bridge-priority 4k;                # Junos 支持 4k/8k 等简写形式（4k=4096），具体平台档位以 set 自动补全与手册核对
        interface ge-0/0/0 {
            edge;                          # 边缘端口快速 forwarding
            bpdu-block-on-edge;            # 边缘口收到 BPDU 时阻断/保护处理（精确阻塞范围按 Junos 版本手册核对）
        }
        interface ge-0/0/1 {
            no-edge;                       # 指向其他交换机的非边缘口
            root-protection;               # Root Protection（等价于 Root Guard 思路，防止本口成为根端口）
        }
    }
}
```

条件：仅作 Junos 配置结构核对；MSTP 场景还需核对 `protocols mstp configuration-name`、`revision-level` 与 `bridge-priority` 及 VLAN 映射与区域基线一致。
检测/噪声：`bpdu-block-on-edge` 与 `root-protection` 触发后端口状态在 `show spanning-tree interface` 的详细输出中显示保护/阻塞标记；不同 Junos 版本日志 message tag 不同，按设备实际 `show log messages` 模板建映射，不硬编码未核对 tag。

### 3. 只读核对命令

```cisco
! Cisco IOS / IOS-XE（只读，不进入配置模式）
show spanning-tree summary                  ! 模式（rapid-pvst/mst）、拓扑变更计数、BPDU Guard 全局默认状态
show spanning-tree vlan 10                  ! Root ID vs Bridge ID、各端口角色（Root/Desg/Altn）与状态（FWD/BLK/LRN）
show spanning-tree interface <IFACE> detail ! 重点看 BPDU Guard is enabled、RootGuard is enabled、portfast、BPDU received 计数、角色/不一致状态
show spanning-tree inconsistentports        ! 直接列出处于 *LOOP_Inc / Root-Inconsistent / PVID_Inc 等不一致状态的端口（排障首选）
show interfaces status err-disabled         ! 列出因 bpduguard、port-security 等进入 err-disabled 的端口及原因列
show port-security                          ! 每端口 Secure/Active MAC、Max/Current MAC、Violation 计数与 Security Action（部分平台为 show interfaces ... port-security 子模式，按平台核对）
show port-security interface <IFACE>
show interfaces <IFACE> switchport          ! 确认 Administrative/Operational Mode（是否误协商成 trunk）、Native VLAN、Trunking VLANs Enabled
show interfaces trunk                       ! 核对各 Trunk 的 Native VLAN 与 Vlans Allowed on Trunk 是否最小化
```

```bash
# Linux 网桥（只读；与上文 R-DEEP-110 命令互补）
bridge -d link show dev <IFACE>              # 显示 guard / root_block / state / learning / locked / mab 等端口标志
ip -d link show master <BR_NAME>             # 查看桥接从属接口标志位（如 BPDU 保护/根阻断原始标志）
cat /sys/class/net/<BR_NAME>/bridge/stp_state 2>/dev/null   # 0=关闭 STP，非 0=开启；root_block 仅在 STP 开启时生效
```

### 4. 基线与告警规则补充

| 基线项 | 期望基线 | 偏离判据 | 误报/例外处理 |
| --- | --- | --- | --- |
| 根桥位置 | 每个 VLAN/MSTI 的 Root Bridge MAC 属于核心/备根资产清单，且优先落在规划的主根设备 | 非维护窗口 Root ID 变成非核心清单 MAC（私接桥或接入交换机抢占根） | 主根故障自动切到备根属正常冗余切换——备根 MAC 必须预置在基线集合里，不能单值写死主根 MAC |
| 边缘保护一致性 | `portfast`（`edge`）与 `bpduguard` 成对出现在接入端口；上联 Trunk 无 `portfast` | 有 `portfast` 无 `bpduguard`（终端私接桥无保护），或有 `bpduguard` 且长期触发于同一接入口 | 接入自协商边缘检测（autoedge）平台按设计文档核对；对长期触发同一端口的告警回溯物理连接 |
| Trunk 最小化 | `allowed vlan` 只含该链路业务必需的 VID；native VLAN 全网一致且两端匹配 | 出现 `1-4094`/`all`、native VLAN 两端不一致、`PVID_Inc` 不一致状态 | 跨机房特殊透明传输链路需架构审批白名单，限定明确端口对 |
| BPDU Filter 管控 | 默认全网禁用（除明确审批白名单外） | 配置审计出现 `spanning-tree bpdufilter enable` 或 `mstpctl setportbpdufilter ... yes` | 极高危基线项：BPDU Filter 让端口忽略 BPDU 并继续转发，物理成环时 STP 失效引发广播风暴 |

Sigma 规则（配置变更削弱 STP 保护方向；事件来源来自配置日志/TACACS 命令计费）：

```yaml
title: Spanning-Tree Protection Weakened via Config Command
id: 4e81d3a2-7b5c-4f20-9d8a-c103f5e6b782
status: experimental
description: Detects configuration commands or command accounting records that disable STP protections or enable BPDU filtering on switch interfaces.
logsource:
    product: network_syslog   # 部署时映射到集中 syslog / TACACS+ 计费采集源
detection:
    sel_tacacs:
        cmd|contains:
            - 'no spanning-tree bpduguard'
            - 'no spanning-tree guard root'
            - 'spanning-tree bpdufilter enable'
            - 'no spanning-tree portfast'
    sel_syslog:
        message|contains:
            - 'no spanning-tree bpduguard'
            - 'no spanning-tree guard root'
            - 'spanning-tree bpdufilter enable'
    condition: sel_tacacs or sel_syslog
falsepositives:
    - 经审批的端口角色调整（终端改为级联交换机端口）在维护窗口内的合法配置变更
    - 自动化配置模板工具在版本升级或模板重下发时短暂改写 STP 配置段
level: high
tags:
    - attack.defense_evasion
```

- 适用与核验：命令字符串 `cmd` 字段主要来自 TACACS+ 命令计费（见 [AAA 与管理面日志检测映射](../../防守检查命令卡/AAA与管理面日志检测映射.md)），Syslog 正文字段映射为 `message`；上规则用两个独立 selection 块（`sel_tacacs` 与 `sel_syslog`）再以 `or` 连接，避免 Sigma 同一 map 内多字段键默认 AND 导致漏报。部署前仍需用后端转换器编译并在小样本日志上确认命中。

补充来源与许可（本节新增）：
- Cisco Layer 2 Configuration Guide（Spanning Tree / Configuring Optional Spanning-Tree Features / Port Security），https://www.cisco.com/ ，厂商文档版权归 Cisco；Junos Layer 2 Switching Documentation（`root-protection`、`bpdu-block-on-edge`），https://www.juniper.net/documentation/ ，版权归 Juniper Networks；取得时间 2026-12-24。本节自写文字与规则 MIT，证据状态 `文档核对`（未在 Cisco/Junos 实机执行配置或 Sigma 转换）。

## 来源与许可

- 来源：mstpd/mstpd（https://github.com/mstpd/mstpd ），固定提交 `2e747d80ad48ffd32ec2f918b48a7c7a3916253b`，2026-12-24 取得，GNU GPL v2（[上游原文/mstpd/LICENSE](上游原文/mstpd/LICENSE)）；**独立归档，不并入自写 MIT 内容**。
- 来源：iproute2（https://github.com/iproute2/iproute2 ），固定 tag `v7.4.0`、提交 `dd6815bf8b7754c2199c7fd40186f7daa7ebbd2c`，2026-12-24 取得，GNU GPL v2（[上游原文/iproute2/COPYING](上游原文/iproute2/COPYING)）；**独立归档，不并入自写 MIT 内容**。
- 来源：secdev/scapy（https://github.com/secdev/scapy ），固定提交 `2c5f2d326c8be8ec1923be3143c378dc91057c67`，2026-12-24 取得，GNU GPL v2（[上游原文/scapy/LICENSE](上游原文/scapy/LICENSE)）；**独立归档，不并入自写 MIT 内容**。
- 来源：IETF RFC 2674（Q-BRIDGE-MIB，https://www.rfc-editor.org/rfc/rfc2674.html ）与 Linux 内核官方文档 Ethernet Bridging（https://www.kernel.org/doc/html/latest/networking/bridge.html ），2026-12-24 取得；HTML 快照分别为 [RFC2674.html](上游原文/文档/RFC2674.html)、[Linux-bridge.html](上游原文/文档/Linux-bridge.html)，RFC 许可见文档版权条款，内核文档遵循其版权许可。**独立归档，不并入自写 MIT 内容**。
- 完整文件说明、原始 URL 与 SHA-256 校验值见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：IEEE 802.1D/1w/1s/1Q 标准原文未归档，状态机细节以 mstpd 源码与内核文档核对；厂商专有 CLI（如 `spanning-tree bpduguard` 类）与自动恢复参数未逐机验证，统一写卡时核对；不复制真实 VLAN/MST 拓扑标识或凭据，示例配置均为占位符。
- 证据状态：文档核对。
