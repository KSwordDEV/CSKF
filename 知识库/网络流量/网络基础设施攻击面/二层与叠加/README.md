# 二层与叠加

本目录保存二层交换（VLAN/802.1Q、STP/RSTP/MSTP、端口保护）与叠加/隧道及链路控制协议（VXLAN、EVPN、MPLS、LDP、SRv6、LACP、LLDP、CDP）的机制拆解与配置核对材料。内容基于 IETF RFC、IEEE 相关编号的公开摘要交叉信息、内核文档与固定提交的开源实现（mstpd、iproute2、FRR、Open vSwitch、lldpd、Scapy）静态核对，仅用于授权隔离实验与防御检测编写，不在生产设备上发送 BPDU、VXLAN、LDP 或伪造邻居/链路发现报文。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [MPLS_SRv6与链路发现协议.md](MPLS_SRv6与链路发现协议.md)
- [VLAN与STP保护机制.md](VLAN与STP保护机制.md)
- [VXLAN与EVPN控制面机制.md](VXLAN与EVPN控制面机制.md)

<!-- kb-navigation:end -->

## 阅读顺序

1. 先读 [VLAN 与 STP 保护机制](VLAN与STP保护机制.md)（R-DEEP-110），掌握 802.1Q 标签字段、BPDU 格式、根桥选举、端口角色与状态机，以及 BPDU Guard、Root Guard 与端口隔离/学习的边界。
2. 再读 [VXLAN 与 EVPN 控制面机制](VXLAN与EVPN控制面机制.md)（R-DEEP-111），对照 RFC 7348/7432/9136 核对 VNI/VTEP、EVPN RT-1..RT-5 路由类型、MAC Mobility 与 ARP/ND 抑制及 FRR 配置。
3. 最后读 [MPLS、SRv6 与链路发现协议](MPLS_SRv6与链路发现协议.md)（R-DEEP-112），核对标签栈/LDP、SRv6 SID 与 SRH 处理，以及 LACP/LLDP/CDP 逐字节抓包字段与欺骗面。
4. 上游原文出处、固定提交与哈希见 [上游原文清单](上游原文/README.md)。

## 相关导航

- [二层与 VXLAN 观测（B-DEEP-085）](../../防守检查命令卡/二层与VXLAN观测.md)（二层基线检查与只读命令卡；VLAN 与 STP 保护蓝队厂商配置与规则补充见 [VLAN与STP保护机制.md](VLAN与STP保护机制.md) 对应章节）
- [网络基础设施攻击面](../README.md)
- [路由协议安全](../路由协议安全/README.md)
- [IPv6 与基础服务](../IPv6与基础服务/README.md)
- [分段绕过与 IPv6（R-AUDIT-36）](../分段绕过与IPv6/README.md)
- [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)

## 来源与许可

- 目录文字与组织为项目原创补写，采用 MIT 许可。
- 第三方源码归档在 `上游原文/` 下独立存放，不并入自写 MIT 内容：mstpd（GPL-2.0，另含 `LICENSE.RSA-MD`）、iproute2（GPL-2.0）、FRR（GPL-2.0-or-later，含 `COPYING` 与 `doc/licenses/GPL-2.0`）、Open vSwitch（Apache-2.0）、lldpd（ISC）、Scapy（GPL-2.0）；IETF RFC HTML 与 kernel.org 文档按各自原始许可条款归档。详见 [上游原文 README](上游原文/README.md)。
- 取得时间：2026-12-24。证据状态为 `文档核对`，未做真机或虚拟交换机运行验证。
