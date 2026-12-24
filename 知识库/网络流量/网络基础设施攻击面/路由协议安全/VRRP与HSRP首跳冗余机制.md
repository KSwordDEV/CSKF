# VRRP 与 HSRP 首跳冗余机制（R-DEEP-109）

范围：按 RFC 5798 核对 VRRPv3 的虚拟 IP/虚拟 MAC、组播与 TTL/Hop Limit 约束、优先级与抢占状态机、Master_Down_Interval/Skew_Time 定时器及取消带内认证的设计理由；对照 keepalived 2.x 源码说明非标准 HMAC/AH 扩展与配置指令；按 RFC 2281 与 Scapy 字段定义核对 HSRPv1/v2 的 UDP 组播、状态机、优先级与同分裁决、认证 TLV 和网关漂移条件，并给出只读命令卡。

安全边界：本文只用于在隔离授权靶场或自有网络做只读配置核对、限时被动抓包与冗余漂移排查；不得在未授权二层网络发送 VRRP/HSRP 报文、伪造 Master 或使用篡改优先级的抢占通告。示例地址仅使用文档网段（`192.0.2.0/24`、`2001:db8::/32`）或私网段（`192.168.0.0/16`），口令与共享密钥一律使用占位符。

## 机制与材料拆解

### 1. VRRPv3 传输、组播地址与链路层边界

- 协议号与组播地址：[RFC5798.html](上游原文/文档/RFC5798.html) 第 5.1.1.2/5.1.2.2 节规定 IPv4 组播目的地址为 `224.0.0.18`（第 824 行），IPv6 组播目的地址为 `FF02:0:0:0:0:0:0:12`（第 862 行）；第 5.1.2.2 节强调这是链路本地范围组播地址：“Routers MUST NOT forward a datagram with this destination address, regardless of its Hop Limit”（第 864–866 行）。IPv6 Next Header 协议号 112（第 873–876 行）。keepalived 对应宏 [vrrp.h](上游原文/keepalived/keepalived/include/vrrp.h) 第 149–150 行定义 `INADDR_VRRP_GROUP "224.0.0.18"` 与 `INADDR6_VRRP_GROUP "ff02::12"`。
- TTL / Hop Limit 255 防线：RFC 5798 第 5.1.1.3 节（第 843–844 行）“The TTL MUST be set to 255. A VRRP router receiving a packet with the TTL not equal to 255 MUST discard the packet”，IPv6 第 5.1.2.3 节（第 870–871 行）同样要求 Hop Limit 必须等于 255。keepalived 在组播模式下落实该检查（[vrrp.c](上游原文/keepalived/keepalived/vrrp/vrrp.c) 第 1034–1041 行 `vrrp->rx_ttl_hl != VRRP_IP_TTL` 时记 `ipTtlError` 并丢弃），同时第 808–820 行支持单播对等体的 `min_ttl`/`max_ttl` 范围核对（单播不受组播 TTL 限制）。该机制只防跨网段远程注入，**不能防同一二层域内伪造源 MAC/IP 且 TTL=255 的注入报文**（RFC 5798 第 9 节第 1867–1870 行亦明确这一限制）。
- 源地址：IPv6 VRRP 源地址为接口链路本地地址（RFC 5798 第 5.1.2.1 节第 855–856 行：“The IPv6 link-local address of the interface the packet is being sent from”）；IPv6 虚拟路由器的第一个虚拟地址必须是关联的链路本地地址（第 5.2.9 节第 985 行），同一报文不得混装 IPv4 与 IPv6 地址（第 988–990 行）。

### 2. VRRPv3 报文布局、虚拟 MAC 与 Scapy 解析差异

- 头部结构（RFC 5798 第 5.2 节，图示第 797 行）：`Version | Type | Virtual Rtr ID | Priority | Count IPvX Addr | Rsvd / Max Adver Int (12 位) | Checksum | IPvX Address(es)`。
  - `Type` 只定义 `1 ADVERTISEMENT`，未知类型必须丢弃（第 5.2.2 节第 899–904 行）。
  - `Virtual Rtr ID`（VRID）范围 1–255，无默认值（第 5.2.1/6.1 节第 996–998 行）。
  - `Max Adver Int` 为 12 位无符号整数，单位厘秒（centiseconds），默认 100 厘秒（1 秒）（第 5.2.7 节第 941–943 行）；Keepalive 间隔不一致时高优先级但发送更慢的 Master 与发送更快的低优先级 Backup 可能产生暂时性双 Master，随后由优先级裁决收敛（RFC 5798 第 5.2.7 节注释第 953–959 行）。
  - `Checksum` 为 16 位反码和，伪首部 next header 设为 112（第 5.2.8 节第 966–971 行）。
  - **VRRPv3 头部没有 Authentication Type 字段**（对比 VRRPv2 的认证字段设计）。
- Scapy 字段核对：[vrrp.py](上游原文/scapy/scapy/layers/vrrp.py) 定义 `IPPROTO_VRRP = 112`（第 19 行）；`VRRP`（第 24–34 行）与 `VRRPv3`（第 55–70 行）均包含 `vrid`（默认 1）、`priority`（默认 100）、`FieldLenField("ipcount", ..., count_of="addrlist", fmt="B")` 与 `addrlist`；VRRPv3 版本下 `addrlist` 使用 `IP6Field`（第 67–70 行按协议族切换条件分支）。用 Scapy 解析流量时先核对 `Version` 再按 v2/v3 偏移解析，避免把 v3 的 12 位 `Max Adver Int` 误对齐到 v2 字段。
- 虚拟 MAC：RFC 5798 第 7.3 节规定 IPv4 虚拟 MAC 为 `00-00-5E-00-01-{VRID}`（第 1527 行），IPv6 为 `00-00-5E-00-02-{VRID}`（第 1536 行）。keepalived 在 [vrrp_vmac.c](上游原文/keepalived/keepalived/vrrp/vrrp_vmac.c) 第 50 行定义基础 MAC 前缀 `{0x00, 0x00, 0x5e, 0x00, 0x01, 0x00}`，第 295–301 行按地址族写入 `0x02` 或 `0x01`，末字节写 `vrrp->vrid`（第 301 行），并通过 `IFLA_ADDRESS` 下发（第 397 行）。若启用 `use_vmac`，交换机上看到的物理出口 MAC 会是该 VMAC 子接口而非物理接口 MAC。

### 3. 优先级、抢占与故障切换定时器

- 优先级取值（RFC 5798 第 5.2.4 节第 911–927 行）：
  - 拥有虚拟 IP（IPvX address owner）的路由器 `MUST` 为 255（第 917–918 行）；Backup 使用 1–254，默认 100（第 920–922 行）。keepalived 对应宏 [vrrp.h](上游原文/keepalived/keepalived/include/vrrp.h) 第 156–158 行：`VRRP_PRIO_OWNER 255`、`VRRP_PRIO_DFL 100`、`VRRP_PRIO_STOP 0`。
  - 优先级 0 表示当前 Master 停止参与 VRRP，用于让 Backup 无需等待 Master 超时即可快速切换（第 924–927 行）。
- 定时器公式（RFC 5798 第 6.1 节）：
  - `Skew_Time = (((256 - priority) * Master_Adver_Interval) / 256)`（第 1045–1048 行，单位厘秒；优先级越低 Skew_Time 越大，避免多个 Backup 同时争抢）。
  - `Master_Down_Interval = (3 * Master_Adver_Interval) + Skew_time`（第 1050–1054 行）。
  - `Master_Down_Timer` 在持续未收到 ADVERTISEMENT 达 `Master_Down_Interval` 时触发（第 1098–1099 行）。默认 `Master_Adver_Interval = 100` 厘秒、优先级 100 时，`Skew_Time ≈ 60.94` 厘秒，`Master_Down_Interval ≈ 360.94` 厘秒（约 3.61 秒）。
- 抢占规则与状态机（RFC 5798 第 6.1/6.4.3 节）：
  - `Preempt_Mode` 默认 `True`，控制 Backup 是否抢占更低优先级 Master（第 1065–1069 行）；关键例外原文：“the router that owns the IPvX address associated with the virtual router always preempts, independent of the setting of this flag”（第 1072–1075 行）——**IP 地址拥有者（优先级 255）不受 `nopreempt` 约束，恢复在线必然抢回 Master**。第 1320 行注明 Master 状态下不检查 `Preempt_Mode` 标志（由收到通告的优先级比较驱动状态转换）。
  - 第 6.4.3 节 Master 收到更高优先级通告时降级（第 1291 行附近），优先级 255 拥有者上线会触发 Backup 立即或短暂延时抢占（`Skew_Time`，第 1279 行）。
  - keepalived 实现对照 [vrrp.c](上游原文/keepalived/keepalived/vrrp/vrrp.c)：第 2201–2215 行检测通告源地址变化并打印 `"master changed from %s to %s"`（第 2212 行），第 2226/2235 行处理 master 变更或优先级非 255 分支；第 2244 行在优先级触发升主分支把 `ms_down_timer` 设为 `VRRP_TIMER_SKEW(vrrp)`；第 2248 行起对 `VRRP_FLAG_NOPREEMPT` 等分支把定时器设为 `VRRP_MS_DOWN_TIMER(vrrp)`（第 2262 行），第 2297–2306 行处理 `!nopreempt`、更低优先级通告且抢占延时已到时的让位。定时器宏见 [vrrp.h](上游原文/keepalived/keepalived/include/vrrp.h) 第 508–509 行（VRRPv3 分支按厘秒换算，优先级取 `256 - effective_priority`，IP owner 特判 255）。

### 4. VRRPv3 认证取消理由与 keepalived 扩展边界

- RFC 取消带内认证：[RFC5798.html](上游原文/文档/RFC5798.html) 第 9 节（第 1819–1835 行）原文：
  - “VRRP for IPvX does not currently include any type of authentication.”（第 1821 行）
  - 早期版本认证“did not provide sufficient security to overcome the vulnerability of misconfigured secrets, causing multiple Masters to be elected”（第 1824–1826 行）。
  - 核心结论：“even if VRRP messages are cryptographically protected, it does not prevent hostile nodes from behaving as if they are a VRRP Master, creating multiple Masters”（第 1827–1829 行），以及“having multiple Masters can cause as much disruption as no routers, which authentication cannot prevent”（第 1832–1833 行）。攻击者无需伪造合法 VRRP 通告即可发 ARP 欺骗或 unsolicited ND 回复达到同类劫持效果（第 1855–1865 行）。
  - 给出的缓解方向是二层端口级过滤：第 1849–1853 行指出支持按端口过滤 ARP/ND 的交换机“could also filter VRRP messages from switch ports associated with end-hosts”。
- keepalived 非标准扩展（仅作配置核对依据，不代表 RFC 互通能力）：
  - [vrrp.h](上游原文/keepalived/keepalived/include/vrrp.h) 第 160–163 行在 `_WITH_VRRP_AUTH_` 编译开关下定义 `VRRP_AUTH_NONE 0`、`VRRP_AUTH_PASS 1`、`VRRP_AUTH_AH 2`（宏注释引用旧版 rfc2338）；[vrrp_parser.c](上游原文/keepalived/keepalived/vrrp/vrrp_parser.c) 第 1483–1504 行解析 `auth_type`（AH/PASS）与 `auth_pass`（超长口令截断告警见第 1504 行），第 2423–2424 行注册配置关键字。
  - 除传统 v2 口令/AH 外，keepalived 还支持报文尾部非标准 HMAC 校验（编译开关 `_WITH_VRRP_AUTH_`，[vrrp_parser.c](上游原文/keepalived/keepalived/vrrp/vrrp_parser.c) 第 1511–1523 行附近设置 `VRRP_AUTH_HMAC_TYPE_SHA256`，默认 SHA-256）与 IPsec AH 校验（[vrrp.c](上游原文/keepalived/keepalived/vrrp/vrrp.c) 第 968–982 行检查“期望 AH 才有 AH 头、未期望则无 AH 头”，第 968–981 行）。
  - 关键风险：两端 `auth_type`、`auth_pass`、HMAC/AH 模式或 VRRP 版本（v2/v3）不一致时，接收方直接丢弃报文，Backup 因 `Master_Down_Interval` 超时而自升 Master，造成**配置错误型双 Master**——这正是 RFC 5798 第 9 节指出的典型失效模式。

```conf
# keepalived VRRP 配置结构示意（字段名与指令来自 vrrp_parser.c 第 2333–2424 行关键字表，非完整生产配置）
global_defs {
    router_id <ROUTER_ID>
}
vrrp_instance <INSTANCE_NAME> {
    state BACKUP
    interface <IFACE>
    virtual_router_id <VRID>          # 1-255，同一二层域同一实例必须一致
    priority <PRIORITY_INT>           # 普通 Backup 1-254；IP owner 由优先级 255 处理
    advert_int 1                      # 秒（vrrp_parser.c 关键字 advert_int）
    nopreempt                         # 启用禁止抢占（注意 IP owner 仍会强制抢占）
    # preempt_delay <SECONDS>         # 与 nopreempt 二选一；单位秒
    authentication {                  # 非标准扩展/旧版兼容：所有节点必须严格一致
        auth_type PASS
        auth_pass <VRRP_AUTH_KEY>
    }
    virtual_ipaddress {
        192.0.2.1/24
    }
}
```

条件：仅在隔离授权靶场或自有设备的离线配置核对中使用；`<VRRP_AUTH_KEY>`、`<ROUTER_ID>`、`<IFACE>`、`<VRID>` 均为占位符；`advert_int` 单位与 keepalived 版本换算以目标版本手册核对。
检测/噪声：本块仅为静态结构示意，不产生网络报文；真实加载配置若修改 `auth_type`/`advert_int`/`nopreempt`，会导致成员状态重置或双 Master 漂移。

### 5. HSRPv1 与 HSRPv2：UDP 组播、状态机、认证与虚拟 MAC

- 传输与地址（RFC 2281 第 4.1/4.2 节，[RFC2281.html](上游原文/文档/RFC2281.html)）：
  - 第 203–204 行：“The standby protocol runs on top of UDP, and uses port number 1985. Packets are sent to multicast address 224.0.0.2 with TTL 1.” 由于 TTL 固定为 1，HSRPv1 报文天然不可跨三层转发；但同一二层广播域内任意主机都能收到。发送源 IP 为接口实地址而非虚拟 IP（RFC 2281 第 4.2 节报文与第 5 节参数说明；Active 与 Standby 各自以自身实地址发包）。
  - 20 字节固定头（图示第 229–231 行）：`Version(4b)|Op Code(4b) | State(8b) | Hellotime | Holdtime | Priority | Group | Reserved | Authentication Data(8B) | Virtual IP Address(4B)`。非 Token Ring 介质 `Group` 取值 0–255（第 348 行）。
- 操作码、状态与计时器：
  - RFC 2281 定义操作码 `Hello(0)`、`Coup(1)`、`Resign(2)`（第 251、257–260 行：Coup 表示希望成为 Active，Resign 表示不再希望作为 Active）。Scapy [hsrp.py](上游原文/scapy/scapy/layers/hsrp.py) 另定义 `HSRPAdvertise`（opcode 3，第 100–112 行）并在 `dispatch_hook`（第 81–87 行）按首字节 version/opcode 分流；v2 `opcode` 枚举为 `{0:"Hello", 1:"Coup", 2:"Resign", 3:"Advertise"}`（第 131–133 行）。
  - 状态值按位编码：`0 - Initial`、`1 - Learn`、`2 - Listen`、`4 - Speak`、`8 - Standby`、`16 - Active`（RFC 2281 第 281–286 行；Scapy `_HSRP_STATES` 第 44–51 行一致）。状态转换链路为 `Initial -> Learn -> Listen -> Speak -> Standby -> Active`，`Speak` 阶段参与组内选举。
  - `Hellotime` 默认建议 3 秒（第 294–301 行）；`Holdtime` SHOULD 至少为 `3 * Hellotime` 且 MUST 大于 `Hellotime`（第 309–312 行），未学习未配置时建议默认 10 秒（第 324–326 行）；`Active` 状态路由器 `MUST NOT` 从其他路由器学习新的 Hellotime/Holdtime（第 319–324 行）。`Coup`/`Resign` 与 Holdtime 超时会改变 Active/Standby 关系。
- 优先级与同分裁决：第 337–342 行原文：“the router with the numerically higher priority wins. In the case of routers with equal priority the router with the higher IP address wins.” 注意与 VRRPv3 的两点差异：HSRP 没有“IP 地址拥有者固定 255”的特殊保留值语义，也没有 `Preempt_Mode` 参数段（抢占行为由 Hello/Coup 处理规则与配置决定，现场默认开启情况以设备手册核对）。
- 认证字段（第 350–355 行）：`Authentication Data` 是 8 字节**明文复用口令**（“a clear-text 8 character reused password”），未配置时建议默认值为 `0x63 0x69 0x73 0x63 0x6F 0x00 0x00 0x00`（即 `cisco` 后补 3 个 NUL）。Scapy v1 类对应字段为 `StrFixedLenField("auth", b"cisco" + b"\x00" * 3, 8)`（[hsrp.py](上游原文/scapy/scapy/layers/hsrp.py) 第 71 行），可直接在抓包中读出明文值。Scapy v1 的 `priority` 默认值写为 120（第 68 行）、`group` 默认 1（第 69 行），这是 Scapy 构造/解析默认值，不能当成全网厂商配置基线。
- 虚拟 MAC 与网桥学习（第 677–701 行）：非 Token Ring 介质的虚拟 MAC 为 `0x00 0x00 0x0C 0x07 0xAC XX`（第 683–684 行，XX 为 HSRP 组号）；Active 路由器 `MUST use the group's virtual MAC address as the source MAC address for its Hello messages`，原文明确其目的为“in order to allow learning bridges to be able to determine which LAN segment the virtual MAC address currently belongs to”（第 692–696 行）。进入 Active 的路由器发送免费 ARP 更新终端 ARP 缓存（第 735–736 行）；接口还 `MUST NOT` 发送 ICMP redirects（第 6.3 节第 767–773 行），避免终端绕过虚拟网关直接学到实 MAC/实地址。
- RFC 2281 安全声明（第 7 节第 806–812 行）：原文 “This protocol does not provide security. The authentication field found within the message is useful for preventing misconfiguration. The protocol is easily subverted by an active intruder on the LAN. This can result in a packet black hole and a denial-of-service attack.” 即明文 `cisco` 口令只能防误配，不能防同网段主动攻击者。
- HSRPv2 与 MD5 认证（Scapy 模型，[hsrp.py](上游原文/scapy/scapy/layers/hsrp.py)）：
  - `HSRPv2` 类（第 121–165 行）：`version=2`、`ipVer`（4 或 6，第 146 行）、16 位 `group`（`XShortField`，第 147 行）、`SourceMACField("identifier")`（第 148 行）、`IntField("priority", 100)` / `IntField("hellotime", 3000)` / `IntField("holdtime", 10000)`（第 149–151 行，注意 Scapy 将毫秒/优先级按 32 位 `IntField` 建模，v1 则是 1 字节 `ByteField`），并按 `ipVer` 条件解析 4 字节 `IPField` 或 16 字节 `IP6Field` 的 `virtualIP`（第 152–165 行）。
  - 认证 TLV：MD5 认证头 `HSRPmd5`（第 203–212 行，`type=4`、`algo=1`、16 字节摘要字段，第 210–212 行起）与 HSRPv2 文本认证 TLV `HSRPv2TextAuth`（第 226 行起）。MD5 TLV 比明文 8 字节字段提升了离线篡改门槛，但不含时间戳的固定组内认证仍存在重放与共享密钥泄露风险，且各厂商 HSRPv2 默认组播/认证细节写卡时核对。
  - 端口与组播绑定（第 240–257 行）：HSRPv1 UDP 1985 → `224.0.0.2`（第 240–241、251 行）；HSRPv2 over IPv4 可 UDP 1985 → `224.0.0.102`（第 242–243、252 行）或 UDP 2029 → `224.0.0.102`（第 244–245、249、252 行），HSRPv2 over IPv6 UDP 2029 → `ff02::66`（第 249、257 行）。抓包过滤若只盯 `udp port 1985` 会漏掉 UDP 2029 与 IPv6 HSRPv2。HSRPv2 的标准虚拟 MAC 前缀在本地归档资料中未独立核实，写卡时核对。

### 6. 网关漂移条件与失效场景归纳

“网关漂移”指终端默认网关的虚拟 IP 不变（或 RA 默认网关变化），但其解析到的虚拟 MAC 所在物理端口、承担转发的实体路由器或响应者身份发生改变。结合上述源码与 RFC 条件，可归纳为七类触发条件：

1. 正常故障切换（超时驱动）：当前 Master 停止发送通告，Backup 在 `Master_Down_Interval = 3*M + Skew_Time`（VRRPv3）或 `Holdtime`（HSRP，通常 10 s 级）到期后接管；此时虚拟 IP 与虚拟 MAC 不变，但 ARP/ND 应答者和交换机的 MAC 转发表项迁移到新物理端口。若免费 ARP/NA 被交换机抑制，或交换机 FDB 静态绑定到旧端口，主机流量将发往“黑洞端口”。
2. 主动释放（优先级 0 / Resign）：VRRP Master 发出 priority=0 通告（RFC 5798 第 924–927 行）或 HSRP Active 发出 `Resign`（RFC 2281 第 260 行），省去超时等待直接让备份接管，漂移窗口更短但仍依赖二层 MAC 学习收敛。
3. 抢占策略与 IP owner 回归：配置允许抢占（VRRP 默认 `Preempt_Mode=True`，或 HSRP 开启抢占）时，更高优先级 Backup 上线会抢回 Master；即使配置了 `nopreempt`，VRRP 的 IP 地址拥有者（priority=255）回归仍会强制抢占（RFC 5798 第 1072–1075 行）。HSRP 同优先级时实 IP 更大者胜出（RFC 2281 第 341–342 行），在维护后重启顺序变化时可能把 Active 切到另一台设备。
4. 配置/认证不一致诱发伪切换：VRID 或 HSRP Group 在同一 VLAN 内重复、VRRPv2/v3 混跑、keepalived `auth_type`/`auth_pass` 或 HMAC/AH 设置两端不一致，会互相丢弃通告并各自宣布成为 Master（[vrrp.c](上游原文/keepalived/keepalived/vrrp/vrrp.c) TTL/版本与认证检查分支；RFC 5798 第 9 节第 1824–1826 行明确指出 misconfigured secrets 导致多 Master）。
5. 二层分区导致分裂脑（Split-brain / Dual Master）：STP 重收敛、Trunk 允许 VLAN 列表误删、组播/广播抑制或风暴控制误伤组播组，使两台路由器各自能活但收不到对方通告；两侧 Backup 都因 `Master_Down_Interval`/`Holdtime` 超时升级为 Master。此时“虚拟 IP+虚拟 MAC”相同但二层转发路径分裂，终端免费 ARP 更新表现为一侧窗口内 MAC 表项在多个端口间抖动（MAC flapping）。按 RFC 5798 第 9 节分析，即使开启 HMAC/AH 或 HSRP MD5 也只能减少外部伪造通告，**无法阻止双 Master 造成的业务中断**。
6. 同二层域内主动伪造通告或 ARP/ND 欺骗：VRRPv3 无带内认证、HSRPv1 默认明文 `cisco` 口令（RFC 2281 第 354–355、806–812 行），任何同网段节点都能发出优先级高于现网 Master/Active 的通告或直接伪造网关 MAC 的 ARP/NA 回复，使网关漂移或流量被旁路引流；VRRP 与 HSRP 协议层都无法独立区分“合法新 Master”与“恶意高优先级节点”。
7. VMAC/物理接口标识与外部状态绑定冲突：keepalived 默认未开启 `use_vmac` 时通告使用物理接口源 MAC 而虚拟 MAC 仍按 `00:00:5e:00:01:{VRID}` 回复 ARP；若上层设备启用了端口 MAC 绑定（如 802.1X/端口安全 sticky/MAC 数量上限）或跨 VMAC 迁移时未同步静态 ARP，物理 MAC 变化与虚拟 MAC 表项迁移会出现不一致。相关端口安全语义见本库 [VLAN与STP保护机制](../二层与叠加/VLAN与STP保护机制.md) 的 `locked`/`sticky` 核对部分。

## 只读命令卡

以下命令仅做本机接口/组播表读取、限时被动抓包、配置语法自检与日志检索；不在未授权二层网络发包。抓包均加 `-c` 包数上限，达到数量自动退出。

- 服务：VRRP / HSRP 首跳冗余网关 ｜ 端口：IP 协议号 112（VRRP）；UDP 1985（HSRPv1、HSRPv2 IPv4）、UDP 2029（HSRPv2 IPv4/IPv6）｜ 动作：只读核对虚拟网关 MAC、组播加入、VRRP/HSRP 通告参数与 Master 切换日志 ｜ 工具：`ip`、`tcpdump`、`keepalived`、`journalctl` ｜ 适用系统与版本：Linux iproute2 v7.x、tcpdump 4.x、keepalived 2.x（对照提交 `2500776e1fe4167cbe92c08fd9e8bef6b1412174`）、systemd journalctl ｜ 前提：在本机或获授权的隔离网络执行；配置自检仅在授权主机上使用，不加 `-t` 严禁启动 ｜ 占位符：`<IFACE>`、`<CONF_PATH>`、`<LOG_SINCE>`、`<VRID>`、`<GROUP_ID>` ｜ 证据状态：文档核对
`ip -d link show`
条件：核对物理接口 MAC 与是否存在 VRRP 虚拟 MAC（VMAC）接口时使用。
作用：列出本机全部二层接口及详细链路属性，检查 `00:00:5e:00:01:*`（VRRPv3 IPv4）或 `00:00:5e:00:02:*`（VRRPv3 IPv6）MAC 前缀。
`ip -d link show type macvlan`
条件：确认 keepalived 创建的 macvlan 类型 VMAC 名称、父接口与 MAC 映射时使用。
作用：`-d` 显示 detail，筛选 `type macvlan` 接口，核对 VMAC 末字节是否对应预期 `<VRID>`。
`ip maddr show dev <IFACE>`
条件：确认本机接口是否加入 VRRP/HSRP 对应二层或 IP 组播组时使用。
作用：查看指定接口的组播 MAC/IP 成员项，VRRP IPv6 对应链路组播映射 `33:33:00:00:00:12`（`ff02::12`），HSRP 对应组播组映射。
`tcpdump -i <IFACE> -nn -vv -c 20 'ip proto 112'`
条件：在已授权的 VRRP IPv4 二层域限时被动抓取最多 20 个 VRRP 通告时使用。
作用：`-nn` 不做域名/端口名解析，`-vv` 输出详细头部字段（优先级、advert int、虚拟地址），`ip proto 112` 只匹配 VRRP，`-c 20` 满数自停。
`tcpdump -i <IFACE> -nn -vv -c 20 'ip6 and proto 112'`
条件：核对 IPv6 VRRPv3 通告源是否为链路本地地址、下一头是否为 112 时使用。
作用：过滤 IPv6 且协议号 112 的报文，配合 `-vv` 查看 Hop Limit 与虚拟 IPv6 地址列表（IPv6 首地址应为虚拟链路本地地址）。
`tcpdump -i <IFACE> -nn -vv -e -c 20 'udp port 1985 or udp port 2029'`
条件：限时被动观察 HSRPv1/v2 通告并核对源 MAC 是否为虚拟 MAC、组 ID 是否为 `<GROUP_ID>` 时使用。
作用：`-e` 打印二层 MAC 头；结合 RFC 2281 第 6.1 节，Active 状态路由器的 Hello 源 MAC 应为 `00:00:0c:07:ac:<XX>` 虚拟 MAC；同时覆盖 UDP 1985 与 2029，避免漏掉 HSRPv2。
`keepalived -t -f <CONF_PATH>`
条件：在授权 Linux 主机上只校验 keepalived 配置文件语法而不启动守护进程时使用（对应 main.c 第 1974 行 `-t, --config-test[=LOG_FILE]` 与第 733 行 `config_test_exit`）。
作用：`-t` 进入配置自检模式并退出，`-f` 指定配置文件路径；以退出码与标准错误输出判断配置是否通过，绝不省略 `-t` 运行。
`journalctl -u keepalived --no-pager --since "<LOG_SINCE>"`
条件：追溯授权主机上 VRRP Master 角色变更与配置告警历史时使用。
作用：只读输出指定时间之后的 keepalived 服务日志，配合正文 vrrp.c 第 2212 行格式串检索 `master changed from`、`invalid TTL/HL`、`Received AH header` 等关键字。
预期输出与失败分支：正常双机环境下被动抓包只应看到单一 Master/Active 源（源 IP 与源 MAC 稳定；HSRP Active Hello 源 MAC 等于虚拟 MAC），`ip maddr` 能看到对应组播成员。若 `tcpdump` 在观察窗口内无输出（可配合系统 `timeout` 限时结束），可能是本机不在该 VLAN/Trunk 未放行或通告周期较长；若短时出现多个源 IP 宣告同一 VRID/Group 且优先级交替，说明存在双 Master、认证/VRID 不一致或伪造通告。`keepalived -t` 非 0 退出时按报错行号修正配置；`ip maddr` 无对应组播地址不代表线上一定异常（组播加入也可由 socket 在接口层面动态维护，写卡时结合进程状态核对）。
检测观测：网络侧与主机的检测信号见下方「检测观测与核对清单」及库内 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
来源与许可：本卡为项目补写（MIT）；命令参数依据 iproute2、tcpdump 通用只读用法及归档 [keepalived/core/main.c](上游原文/keepalived/keepalived/core/main.c)、[vrrp.c](上游原文/keepalived/keepalived/vrrp/vrrp.c)、[RFC2281.html](上游原文/文档/RFC2281.html)，证据状态为 `文档核对`（未在本机启动 keepalived 或执行抓包实测）。

## 检测观测与核对清单

- 控制面信号（VRRP）：IP 协议号 112、目的 `224.0.0.18` 或 `ff02::12`、源 IP 非已登记 Master/Backup 清单；同一 VRID 出现多个源 IP 同时声称 `priority` 高者（Dual Master）；`Priority=0` 通告（合法主动让位与异常退出混同排查）；`Priority=255` 源 IP 非虚拟 IP 拥有者；`Max Adver Int` 变化（RFC 5798 第 1043 行要求 Backup 采用收到的间隔参与 Skew_Time 计算）或通告间隔剧烈抖动；TTL/Hop Limit 不等于 255（若出现在链路上说明源或上游存在违规转发）。
- 控制面信号（HSRP）：UDP 1985/2029 目的为 `224.0.0.2`、`224.0.0.102` 或 `ff02::66`；`Op Code` 出现 `Coup(1)` 或 `Resign(2)`；`State` 在 `Initial(0)/Listen(2)/Speak(4)/Standby(8)/Active(16)` 间频繁翻转；源 MAC 与 `State=Active(16)` 期望的虚拟 MAC `00:00:0c:07:ac:<XX>` 不一致；`Auth Data` 为默认 `63 69 73 63 6f 00 00 00`（明文 `cisco`）或明文口令可被直接读取；同一 Group 内 `Hellotime`/`Holdtime` 不一致或出现 `Holdtime <= Hellotime`（违反 RFC 2281 第 311–312 行）。
- 主机与交换日志字段：keepalived syslog 中的 `master set to`、`master changed from <旧IP> to <新IP>`（格式串见 vrrp.c 第 2208/2212 行）、`invalid TTL/HL`、`IPSEC AH`/`AH header` 错误、`auth` 失败与状态切换时间戳；交换机侧 MAC 地址漂移告警（MAC move/flap）、端口 VLAN/STP 拓扑变化通知（TCN）、接口 up/down 与端口安全违规记录；主机侧默认网关 ARP 条目对应的 MAC 或物理邻居端口映射突变。
- 误报边界：
  - 计划内维护窗口重启网关、人为 shutdown 接口触发 priority=0 让位或 `Resign`，属于正常切换；用变更窗口与运维工单过滤。
  - VRRP IP 地址拥有者重启恢复后必然抢占（priority=255，不受 `nopreempt` 限制），若监控只看 `nopreempt` 配置会把预期行为误报为异常抢占。
  - HSRP `State` 字段是枚举值而非连续整数递增（2 Listen、4 Speak、8 Standby、16 Active），统计状态“单调上升/下降”的阈值逻辑不适用；应按离散状态机白名单匹配。
  - `ip maddr` 看不到组播组、主机抓包看不到 VLAN 标签（VLAN offload）或镜像口只镜像上行流量，都可能造成“看似无通告”的假阴性；结合交换机配置导出与多点抓包确认。
  - 单一链路网络接入 hub/镜像流量汇聚、端口镜像双向重复，会把同一组播包重复计数为“多源/重传”，以源 IP+源 MAC+VRID/Group 去重后再判定。
- 关联阅读：[BGP机制与劫持复现边界](BGP机制与劫持复现边界.md)（同目录路由协议控制面安全）、[网络分段绕过与IPv6（R-AUDIT-36）](../分段绕过与IPv6/README.md)（VLAN Trunk 与双栈隔离差异）、[IPv6 ND 与 RA 安全机制](../IPv6与基础服务/IPv6_ND与RA安全机制.md)（IPv6 默认网关 RA/SLAAC 侧首跳劫持面）。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 来源与许可

- 来源：IETF RFC 5798（Virtual Router Redundancy Protocol (VRRP) Version 3 for IPv4 and IPv6，https://www.rfc-editor.org/rfc/rfc5798.html ）与 RFC 2281（Cisco Hot Standby Router Protocol (HSRP)，https://www.rfc-editor.org/rfc/rfc2281.html ），2026-12-24 取得，许可见各文档版权条款（IETF Trust / Internet Society）；官方 HTML 快照见 [RFC5798.html](上游原文/文档/RFC5798.html)、[RFC2281.html](上游原文/文档/RFC2281.html)，归档清单见 [上游原文/README.md](上游原文/README.md)。**独立归档，不并入自写 MIT 内容**。
- 来源：acassen/keepalived（https://github.com/acassen/keepalived ），固定提交 `2500776e1fe4167cbe92c08fd9e8bef6b1412174`，2026-12-24 取得，GNU GPL v2（[上游原文/keepalived/COPYING](上游原文/keepalived/COPYING)）；**独立归档，不并入自写 MIT 内容**。
- 来源：secdev/scapy（https://github.com/secdev/scapy ），固定提交 `2c5f2d326c8be8ec1923be3143c378dc91057c67`，2026-12-24 取得，GNU GPL v2（[上游原文/scapy/LICENSE](上游原文/scapy/LICENSE)）；**独立归档，不并入自写 MIT 内容**。各文件 SHA-256 校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：RFC 与源码仅用于协议机制、配置字段和检测条件静态核对；keepalived `auth_type`/`auth_pass` 为非标准扩展，跨厂商互通与 HSRPv2 默认参数以目标设备手册核对；只读命令卡未在本机运行实测，所有示例地址与密钥均为占位或文档网段。
- 证据状态：文档核对。
