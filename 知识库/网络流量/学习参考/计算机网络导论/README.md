# An Introduction to Computer Networks

Peter L Dordal 的网络教材，desktop edition 2.0.11。这里收下表中的 20 个完整章节，英文原文与图片按取得时保存。可直接打开 [HTML 导航](index.html)。许可、版本和逐文件校验值见 [来源说明](来源说明.md)。

初读顺序沿用原书。第 1 章给出全景，之后可先读第 9、10、16、17 章，再回来补链路与路由。第 18—22 章适合第二遍阅读。原书编号中的缺口代表本地未收章节。

| 完整章 | 内容与前置 |
| --- | --- |
| [1 网络概述与分层](01-网络概述与分层.html) | 从零开始；分层、分组、IP、DNS 与传输概览。 |
| [2 以太网基础](02-以太网基础.html) | 先读第 1 章；帧、交换机和不同速率的以太网。 |
| [3 进阶以太网与 VLAN](03-进阶以太网与VLAN.html) | 先读第 2 章；生成树、VLAN 与交换网络。 |
| [6 链路与帧](06-链路与帧.html) | 知道分组是什么；编码、成帧和时分复用。 |
| [7 分组与时延](07-分组与时延.html) | 会做速率与时间的简单换算；时延、分组大小与差错检测。 |
| [8 滑动窗口](08-滑动窗口.html) | 先读第 7 章；停等、窗口和瓶颈。 |
| [9 IPv4](09-IPv4.html) | 先读第 1 章的 IP 概览；标头、子网、分片与 NAT。 |
| [10 DNS、ARP 和 DHCP](10-DNS与ARP和DHCP.html) | 先读第 9 章；名称解析、地址解析、地址分配与 ICMP。 |
| [11 IPv6](11-IPv6.html) | 已了解 IPv4；IPv6 地址、标头、邻居发现与自动配置。 |
| [12 IPv6 附加特性](12-IPv6附加特性.html) | 先读第 11 章；ICMPv6、双栈、隧道与互通。 |
| [13 路由更新算法](13-路由更新算法.html) | 会读 IP 转发表；距离向量、链路状态和收敛。 |
| [14 大规模 IP 路由](14-大规模IP路由.html) | 先读第 9、13 章；CIDR、地址聚合与分层路由。 |
| [15 BGP](15-BGP.html) | 先读第 14 章；自治系统路径、路由策略与聚合。 |
| [16 UDP 传输](16-UDP传输.html) | 知道 IP 只负责尽力交付；UDP、TFTP 与 RPC。 |
| [17 TCP 传输基础](17-TCP传输基础.html) | 先读第 8、16 章；连接、报文、状态机与套接字例子。 |
| [18 TCP 问题与替代方案](18-TCP问题与替代方案.html) | 先读第 17 章；TIMEWAIT、重传、窗口和流量控制。 |
| [19 TCP Reno 与拥塞管理](19-TCP-Reno与拥塞管理.html) | 已理解滑动窗口与重传；慢启动、快速恢复与 SACK。 |
| [20 TCP 动态行为](20-TCP动态行为.html) | 先读第 19 章；排队、瓶颈竞争与公平性。 |
| [21 TCP 动态行为进阶](21-TCP动态行为进阶.html) | 先读第 20 章；AIMD、主动队列管理与有损链路。 |
| [22 较新的 TCP 实现](22-较新的TCP实现.html) | 先读第 19—21 章；CUBIC、BBR 与其他实现比较。 |

[原书序言与许可](序言与许可.html) 另存，不计入上述 20 章。原文图注与图片留在各章中。

<!-- kb-navigation:start -->

- [_images/](_images/README.md)
- [_static/](_static/README.md)
- [01-网络概述与分层.html](01-网络概述与分层.html)
- [02-以太网基础.html](02-以太网基础.html)
- [03-进阶以太网与VLAN.html](03-进阶以太网与VLAN.html)
- [06-链路与帧.html](06-链路与帧.html)
- [07-分组与时延.html](07-分组与时延.html)
- [08-滑动窗口.html](08-滑动窗口.html)
- [09-IPv4.html](09-IPv4.html)
- [10-DNS与ARP和DHCP.html](10-DNS与ARP和DHCP.html)
- [11-IPv6.html](11-IPv6.html)
- [12-IPv6附加特性.html](12-IPv6附加特性.html)
- [13-路由更新算法.html](13-路由更新算法.html)
- [14-大规模IP路由.html](14-大规模IP路由.html)
- [15-BGP.html](15-BGP.html)
- [16-UDP传输.html](16-UDP传输.html)
- [17-TCP传输基础.html](17-TCP传输基础.html)
- [18-TCP问题与替代方案.html](18-TCP问题与替代方案.html)
- [19-TCP-Reno与拥塞管理.html](19-TCP-Reno与拥塞管理.html)
- [20-TCP动态行为.html](20-TCP动态行为.html)
- [21-TCP动态行为进阶.html](21-TCP动态行为进阶.html)
- [22-较新的TCP实现.html](22-较新的TCP实现.html)
- [bgp.html](bgp.html)
- [bigrouting.html](bigrouting.html)
- [dynamicsA.html](dynamicsA.html)
- [dynamicsB.html](dynamicsB.html)
- [ethernet1.html](ethernet1.html)
- [ethernet2.html](ethernet2.html)
- [index.html](index.html)
- [intro.html](intro.html)
- [ipv4.html](ipv4.html)
- [ipv4companions.html](ipv4companions.html)
- [ipv6a.html](ipv6a.html)
- [ipv6b.html](ipv6b.html)
- [links.html](links.html)
- [newtcps.html](newtcps.html)
- [packets.html](packets.html)
- [preface.html](preface.html)
- [reno.html](reno.html)
- [routing.html](routing.html)
- [slidingwindows.html](slidingwindows.html)
- [tcpA.html](tcpA.html)
- [tcpB.html](tcpB.html)
- [udp.html](udp.html)
- [序言与许可.html](序言与许可.html)
- [来源说明.md](来源说明.md)

<!-- kb-navigation:end -->
