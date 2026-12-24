# 上游原文清单（二层与叠加）

取得时间：2026-12-24。本目录由 R-DEEP-110（VLAN 与 STP 保护机制）、R-DEEP-111（VXLAN 与 EVPN 控制面机制）、R-DEEP-112（MPLS、SRv6 与链路发现协议）三篇自写文档共用。所有文件均为按固定提交、固定 tag 或官方页面复制/抓取的原文，未改写；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## mstpd/mstpd（R-DEEP-110）

- 来源 URL：https://github.com/mstpd/mstpd
- 固定提交：`2e747d80ad48ffd32ec2f918b48a7c7a3916253b`（`git clone --depth 1`）
- 许可：GNU General Public License v2（见 `mstpd/LICENSE`；部分 MD5 代码另见 `mstpd/LICENSE.RSA-MD`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 STP/RSTP/MSTP BPDU 结构、版本兼容检查、BPDU Guard、restrictedRole（Root Guard）与 `mstpctl` 命令参数；不在生产网桥启用测试配置

| 文件（相对本目录） | 用途 |
| --- | --- |
| `mstpd/LICENSE` | GNU GPL v2 许可全文 |
| `mstpd/LICENSE.RSA-MD` | MD5 相关代码附加许可原文 |
| `mstpd/mstp.h` | VLAN/MSTID 上限、桥标识优先级位、MST 配置标识（32B 名称、2B 修订、16B 摘要）、紧凑 `bpdu_t`、BPDU 类型与标志位偏移、端口角色枚举 |
| `mstpd/mstp.c` | BPDU 接收校验与处理（`MSTP_IN_rx_bpdu`）、`BpduGuardPort` 关闭端口、`bpduFilterPort` 丢弃计数、`restrictedRole` 根优先级向量计算、默认 `ForceProtocolVersion` |
| `mstpd/ctl_main.c` | `mstpctl` 子命令表（`setforcevers`、`setbpduguard`、`setportrestrrole`、`setportbpdufilter`、`setportadminedge`、`settreeprio` 等）及参数范围 |

## iproute2（R-DEEP-110、R-DEEP-111）

- 来源 URL：https://github.com/iproute2/iproute2 （本地 `git remote get-url origin` 实测地址；上游镜像 https://git.kernel.org/pub/scm/network/iproute2/iproute2.git ）
- 固定 tag：`v7.4.0`，提交 `dd6815bf8b7754c2199c7fd40186f7daa7ebbd2c`
- 取得时间：2026-12-24
- 许可：GNU General Public License v2（见 `iproute2/COPYING`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 `ip link type vlan`、`ip link type vxlan` 与 `bridge link` 参数语义、默认值和卸载注意事项；不在生产链路增删接口或网桥标志

| 文件（相对本目录） | 用途 |
| --- | --- |
| `iproute2/COPYING` | GNU GPL v2 许可全文 |
| `iproute2/man/man8/bridge.8` | 网桥端口 `guard`（收到 BPDU 关闭端口）、`root_block`（Root Guard）、`state`、`learning`、`locked`/`mab`、FDB `sticky` 与 VLAN `pvid`/`untagged` 语义 |
| `iproute2/man/man8/ip-link.8.in` | VLAN `protocol`（802.1q/802.1ad）、`id`、`reorder_hdr` 抓包隐藏标签说明；VXLAN `id`、`dev`、`group`/`remote`、`df`、`dstport`、`reserved_bits`、`learning`、`proxy` 参数 |

## FRRouting/frr（R-DEEP-111）

- 来源 URL：https://github.com/FRRouting/frr
- 固定提交：`a006dd4aba4aa0906b374b1a4626f8184553659f`（`git clone --depth 1`）
- 许可：文件级 SPDX 标识为 `GPL-2.0-or-later`（见 `bgp_evpn.h`、`bgp_evpn.c` 首行；项目综合许可说明见 `frr/COPYING`，GPL v2 全文见 `frr/doc/licenses/GPL-2.0`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 BGP EVPN 路由类型、前缀构造函数、本端 MAC/IP 与 VNI 添加流程和 VTY 查看/配置命令；不连接真实 BGP 邻居或下发配置

| 文件（相对本目录） | 用途 |
| --- | --- |
| `frr/COPYING` | FRRouting 许可结构说明（各文件以 SPDX 标识为准） |
| `frr/doc/licenses/GPL-2.0` | GNU GPL v2 许可全文 |
| `frr/bgpd/bgp_evpn.h` | EVPN 模块对外接口：type-5 路由宣告/撤销、`bgp_evpn_local_macip_add`、本地 VNI/L3VNI 管理 |
| `frr/bgpd/bgp_evpn_private.h` | 路由类型字符串表（`AD`/`MACIP`/`IMET`/`ES`/`IP-PREFIX`）与 type-1/2/3/4/5 前缀构造内联函数 |
| `frr/bgpd/bgp_evpn.c` | EVPN 导入/导出、RT 处理与抑制、`bgp_evpn_advertise_type5_route`、`bgp_evpn_local_macip_add` 等实现 |
| `frr/bgpd/bgp_evpn_vty.c` | `show [ip] bgp l2vpn evpn` 只读查看命令、EVPN 前缀展示格式（type-1 至 type-5）、`advertise-all-vni`、`advertise-default-gw`、`rd`、`route-target` 配置关键字 |

## openvswitch/ovs（R-DEEP-112）

- 来源 URL：https://github.com/openvswitch/ovs
- 固定提交：`64638dac3fc5d122e01a1236fb8a2d959b9e82e4`（`git clone --depth 1`）
- 许可：Apache License 2.0（见 `ovs/LICENSE` 与 `lacp.c` 文件头）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 802.1AX LACP 状态标志、快慢超时、伙伴信息比较与状态机转换；不绑定真实物理网卡或发送 LACPDU

| 文件（相对本目录） | 用途 |
| --- | --- |
| `ovs/LICENSE` | Apache 2.0 许可全文 |
| `ovs/lib/lacp.h` | LACP 对外状态枚举与配置结构 |
| `ovs/lib/lacp.c` | `LACP_STATE_ACT`/`TIME`/`AGG`/`SYNC`/`COL`/`DIST`/`DEF`/`EXP` 八位状态定义、快慢发送间隔（30000 ms 等）与超时状态机 |

## lldpd（R-DEEP-112）

- 来源 URL：https://github.com/lldpd/lldpd
- 固定提交：`103310b724be7e0f758ce12b11fd13a5da6b4338`（`git clone --depth 1`）
- 许可：ISC License（见 `lldpd/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 LLDP/CDP 组播 MAC、EtherType/LLC SNAP 常量、TLV 编号、默认 TTL 与报文构造/解析边界；不运行守护进程伪造邻居信息

| 文件（相对本目录） | 用途 |
| --- | --- |
| `lldpd/LICENSE` | ISC 许可全文 |
| `lldpd/src/daemon/frame.h` | `POKE_START/END_LLDP_TLV` 与 `POKE_START/END_CDP_TLV` 宏：证明 LLDP TLV 长度不含 2 字节头，而 CDP TLV 长度包含 Type+Length 4 字节头 |
| `lldpd/src/daemon/lldpd.h` | BPF 过滤串（`ether proto 0x88cc`、`01:80:c2:00:00:0e/03/00`、CDP `01:00:0c:cc:cc:cc`）与 `ETH_P_LLDP` |
| `lldpd/src/daemon/lldp-tlv.h` | 三个 LLDP 目的组播 MAC 常量、TLV 类型编号（End=0、Chassis=1、Port=2、TTL=3 等）及 802.1/802.3 组织 TLV OUI 与子类型 |
| `lldpd/src/daemon/protocols/lldp.c` | LLDP 帧构造（组播目的 MAC、源 MAC、可选 VLAN 标签、Chassis/Port/TTL/System 等 TLV）与接收解析、目的 MAC 检查 |
| `lldpd/src/daemon/protocols/cdp.h` | CDP 目的 MAC `01:00:0c:cc:cc:cc`、LLC OUI `00:00:0c`、PID `0x2000`、CDP TLV 编号与能力位定义 |
| `lldpd/src/daemon/protocols/cdp.c` | CDP 报文发送构造（默认 TTL 180）、TLV 解析（Device/Addresses/Port/Capabilities/Version/Platform/NativeVLAN 等）与长度校验 |

## scapy（R-DEEP-110、R-DEEP-111、R-DEEP-112）

- 来源 URL：https://github.com/secdev/scapy
- 固定提交：`2c5f2d326c8be8ec1923be3143c378dc91057c67`（`git clone --depth 1`）
- 许可：GNU General Public License v2（见 `scapy/LICENSE`；各 contrib 文件 SPDX 为 `GPL-2.0-or-later`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对抓包字段位宽、默认值与绑定关系；不用构造报文接口向真实网络注入流量

| 文件（相对本目录） | 用途 |
| --- | --- |
| `scapy/LICENSE` | GNU GPL v2 许可全文 |
| `scapy/scapy/layers/l2.py` | `Dot1Q`（prio 3 位、dei 1 位、vlan 12 位、type）与 `STP` 字段（bpdutype、bpduflags、rootid/pathcost/bridgeid/portid、BCD 浮点定时器） |
| `scapy/scapy/layers/vxlan.py` | VXLAN 头字段与标志位、`vni`（24 位 `X3BytesField`） |
| `scapy/scapy/layers/inet6.py` | `IPv6ExtHdrSegmentRouting`（SRH：`nh`、`len`、`type=4`、`segleft`、`lastentry`、Flags 位、`tag`、`addresses`、TLV 长度计算） |
| `scapy/scapy/contrib/mpls.py` | `MPLS` 标签项（label 20 位、cos 3 位、s 1 位、ttl 8 位）、自底向上栈解析与底层协议推断（IP/IPv6/EoM CW） |
| `scapy/scapy/contrib/lacp.py` | `LACP` TLV 字段（actor/partner system_priority、system、key、port_priority、port_number、state、collector_max_delay）及 `subtype=1` 绑定 |
| `scapy/scapy/contrib/lldp.py` | `LLDPDU` TLV 类型表、标准帧结构顺序要求、ChassisID/PortID 子类型与 Management Address TLV |

## IETF RFC 与 Linux 内核官方文档 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取保存，未改写。RFC 许可见各文档版权条款（IETF Trust 或早期 Internet Society 条款），Linux 内核文档遵循 GPL-2.0 及内核文档相应许可；**独立归档，不并入自写 MIT 内容**。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC2674.html` | https://www.rfc-editor.org/rfc/rfc2674.html | Q-BRIDGE-MIB：802.1Q VLAN 对象（`dot1qVlanIndex`、`dot1qPvid`、入口过滤与可接受帧类型） |
| `文档/RFC7348.html` | https://www.rfc-editor.org/rfc/rfc7348.html | VXLAN：24 位 VNI、8 字节 VXLAN 头与 `I` 位、UDP 4789、源端口哈希、UDP 校验和置 0 规则、分片要求与组播学习 |
| `文档/RFC7432.html` | https://www.rfc-editor.org/rfc/rfc7432.html | BGP EVPN：AFI 25/SAFI 70、RT-1/2/3/4 编码、MAC Mobility 扩展团体、第 10 节 ARP/ND 抑制与 MAC-only 解耦 |
| `文档/RFC9136.html` | https://www.rfc-editor.org/rfc/rfc9136.html | EVPN IP Prefix（RT-5）：Length 34/58、NLRI 字段、Overlay Index 与零标签 “treat as withdraw” |
| `文档/RFC9135.html` | https://www.rfc-editor.org/rfc/rfc9135.html | EVPN IRB（集成路由与桥接）模型，用于理解 L2VNI 与 L3VNI/SVI 网关关系 |
| `文档/RFC3031.html` | https://www.rfc-editor.org/rfc/rfc3031.html | MPLS 架构：标签绑定、LSP、Label Swapping、Implicit NULL、TTL 处理与安全考虑 |
| `文档/RFC3032.html` | https://www.rfc-editor.org/rfc/rfc3032.html | MPLS 标签栈 4 字节编码（Label 20 位/Exp 3 位/S 1 位/TTL 8 位）、栈底规则、0/2 等特殊标签、以太网类型 0x8847 |
| `文档/RFC5036.html` | https://www.rfc-editor.org/rfc/rfc5036.html | LDP 规范：UDP 发现 Hello、TCP 会话、端口 646、PDU/消息/TLV 与 U 位、Label Mapping、TCP MD5 认证 |
| `文档/RFC8754.html` | https://www.rfc-editor.org/rfc/rfc8754.html | SRH（Routing Type 4）：报文格式、Segments Left/Last Entry、Segment List 逆序编码、可变性字段与 HMAC TLV |
| `文档/RFC8986.html` | https://www.rfc-editor.org/rfc/rfc8986.html | SRv6 Network Programming：Locator/Function/Argument 结构、End/End.X/End.DT4/End.DT6 等行为与 Flavor（PSP/USP/USD） |
| `文档/Linux-bridge.html` | https://www.kernel.org/doc/html/latest/networking/bridge.html | Linux 内核网桥文档：组地址 `01:80:C2:00:00:0X`、`STP_MODE`、端口状态（DISABLED 与 BPDU filter 说明） |
| `文档/Linux-bonding.html` | https://www.kernel.org/doc/html/latest/networking/bonding.html | Linux Bonding 文档：`802.3ad`（动态链路聚合）模式与 `lacp_rate`/`ad_select` 参数 |
