# 网络分段绕过与 IPv6 双栈隔离逃逸（R-AUDIT-36）

范围：梳理 VLAN/ACL/微隔离策略的绕过条件、IPv4/IPv6 双栈与隧道绕行、IPv6 RA/DHCPv6/邻居发现与隔离设备配置差异，供授权网段基线核查与检测规则设计使用。

安全边界：仅在隔离实验台或自有测试网段做只读核对与受控验证，不对真实第三方网络发送 RA、DHCPv6 或 Redirect 报文。

## 机制与材料拆解

### 1. 隔离边界为何在双栈下失效

- 分段通常按 IPv4 子网、ACL 与安全组写策略；主机启用 IPv6 后，即使 IPv4 被隔离，链路本地地址 `fe80::/10` 与无状态自动配置地址仍可在同一二层域内通信。
- 隔离设备的常见差异：
  - 交换机/防火墙仅对 IPv4 ACL 生效，IPv6 走默认放行或无状态路径。
  - 未启用 RA Guard / DHCPv6 Guard / ND Inspection。
  - 管理口与业务口共用 VLAN，或 802.1Q Trunk 未限制允许 VLAN 与本征 VLAN。
  - 微隔离代理只装 IPv4 规则或只上报 IPv4 五元组。
- 核对时按 `<SEGMENT_ID>`、`<VLAN_ID>`、`<IPV4_SUBNET>`、`<IPV6_PREFIX>`、`<DEVICE_ROLE>` 逐项对齐资产与策略。

### 2. RA / 邻居发现机制（RFC 4861、RFC 4862）

- [文档/RFC4861.html](上游原文/文档/RFC4861.html) 第 4.2 节路由器通告报文字段规定：“Source Address MUST be the link-local address assigned to the interface from which this message is sent”。
- 同节定义 `M` 位 “Managed address configuration”：“When set, it indicates that addresses are available via Dynamic Host Configuration Protocol [ DHCPv6 ]”；`O` 位 “Other configuration”：“When set, it indicates that other configuration information is available via DHCPv6. Examples of such information are DNS-related information or information on other servers within the network.”
- 原文补充：“If the M flag is set, the O flag is redundant and can be ignored because DHCPv6 will return all available configuration information”；`Router Lifetime` 为“The lifetime associated with the default router in units of seconds”。
- 第 2 节把发现过程拆为“Router Solicitation and Router Advertisement messages, a pair of Neighbor Solicitation and Neighbor Advertisements messages, and a Redirect message”，并包含重复地址检测（DAD）。
- [文档/RFC4862.html](上游原文/文档/RFC4862.html) 第 5.5.3 节 RA 处理规则：
  - a) “If the Autonomous flag is not set, silently ignore the Prefix Information option.”
  - b) “If the prefix is the link-local prefix, silently ignore the Prefix Information option.”
  - c) “If the preferred lifetime is greater than the valid lifetime, silently ignore the Prefix Information option.”
  - d) 满足条件时把广播前缀与接口标识拼成地址：“form an address (and add it to the list) by combining the advertised prefix with an interface identifier of the link”。
- 机制结论：一旦非授权 RA 进入二层域，主机可自动获得新前缀与默认路由；`M`/`O` 位进一步指示主机向 DHCPv6 请求地址或 DNS 等配置。

### 3. 上游工具对 RA / DHCPv6 / Redirect 的实现证据（只读机制核对）

- [thc-ipv6/fake_router6.c](上游原文/thc-ipv6/fake_router6.c) 的 `help()`：“Announce yourself as a router and try to become the default router. If a non-existing link-local or mac address is supplied, this results in a DOS.”
- `send_rs_reply()` 先判定 `ipv6hdr[6] != NXT_ICMP6 || ipv6hdr[40] != ICMP6_ROUTERSOL || header->caplen < 14 + 40 + 2`，再调用 `thc_add_icmp6(pkt, &pkt_len, ICMP6_ROUTERADV, 0, 0xff080800, frbuf, frbuflen, 0)`。
- `main()` 使用 `string[] = "ip6 and icmp6 and dst ff02::2"` 监听 RS，目的地址为 `ff02::1`；`-H/-F/-D` 可添加逐跳、分片与目的选项扩展头，说明只检查固定偏移的过滤器存在盲区。
- [thc-ipv6/fake_dhcps6.c](上游原文/thc-ipv6/fake_dhcps6.c) 的 `help()`：“Fake DHCPv6 server. Use to configure an address and set a DNS server”，说明 `M`/`O` 位打开后的 DHCPv6 配置面（地址与 DNS 服务器）是独立隔离检查点。
- [thc-ipv6/redir6.c](上游原文/thc-ipv6/redir6.c) 的 `help()`：“Implant a route into victim-ip, which redirects all traffic to target-ip to new-ip. You must know the router which would handle the route. If the new-router-mac does not exist, this results in a DOS.”
- [thc-ipv6/thc-ipv6.8](上游原文/thc-ipv6/thc-ipv6.8) 列出上述工具的命令行语义，[thc-ipv6/README.md](上游原文/thc-ipv6/README.md) 给出项目范围与依赖。

### 4. VLAN / 微隔离与隧道绕行条件

- 802.1Q Trunk 与接入端口：仅在端口级做 VLAN 划分而未限制本征 VLAN、未关闭未用 Trunk、或允许跨 VLAN 的 IPv6 组播透传时，二层隔离与三层 ACL 的口径可能不一致。
- 微隔离策略：基于进程/身份的代理若只钩住 IPv4 socket 或只上报 IPv4 五元组，双栈主机可用 IPv6 直连允许列表之外的服务；按 `<HOST_IPV4>` 与 `<HOST_IPV6>` 双向核对策略命中。
- 隧道绕行：6in4（协议 41）、6to4（`2002::/16`）、Teredo（`2001::/32`）、GRE 与用户态 VPN 会把被隔离的 IPv6 载荷封装为边界设备放行的 IPv4 协议；检测侧应同时核对 IP 协议号与封装限制，而不是只看目的端口。
- 前提边界：上述条件成立不代表“可跨越受控边界”；生产核对以配置导出、流表与抓包证据为准，不在真实网络注入 RA/DHCPv6/Redirect。

### 5. 隔离设备配置核对对照表

| 检查对象 | 应核对的配置点 | 失配时的表现 |
| --- | --- | --- |
| 接入交换机 | 端口 VLAN、本征 VLAN、未用 Trunk、IPv6 组播透传 | 非授权 RA 跨端口到达主机 |
| 三层网关 | RA Guard、DHCPv6 Guard、ND Inspection、M/O 位策略 | 主机采纳非规划前缀或 DNS |
| 边界防火墙 | IPv4 与 IPv6 ACL 对等性、协议 41/47 过滤、状态表 | IPv6 或隧道流量绕过 IPv4 策略 |
| 微隔离代理 | IPv4/IPv6 双栈规则、进程与五元组上报 | 仅 IPv4 命中，IPv6 直连成功 |
| 主机协议栈 | 默认路由列表、SLAAC 地址、DAD 状态、DNS 服务器 | 出现未登记 `fe80::/10` 路由与地址 |
| 解析器 | 本地递归与 DoH/DoT 出口、响应策略 | 私网应答过滤被旁路 |

### 6. 证据边界

- 本页只从 RFC 与上游源码推导机制与检查点，未编译 thc-ipv6，也未在二层域发送任何 RA、DHCPv6 或 Redirect。
- 表内“失配时的表现”是核对假设，现场是否成立以配置导出、流表与授权镜像口抓包为准。
- 厂商设备对 RA Guard 的实现位置（接入层 vs 汇聚层）与日志字段写卡时核对。

## 检测观测与核对清单

- 控制面信号：非授权源发出的 ICMPv6 Type 134（RA）、Type 137（Redirect）、DHCPv6 Advertise/Reply。
- RA 字段：与已登记网关列表不符的 `M`/`O` 位、Router Lifetime、Prefix Information 的 `A` 位与前缀，出现即告警。
- 主机侧信号：出现未登记 `fe80::/10` 默认路由、本机新增非规划前缀的全局地址、DNS 服务器地址变更、DAD 失败计数上升、邻居缓存中出现陌生链路层地址。
- 网络设备字段：交换机端口 VLAN/Trunk 许可列表、RA Guard 丢弃计数、DHCPv6 Guard 丢弃计数、IPv6 ACL 命中计数、防火墙 IPv6 会话表与 IPv4 会话表对照；精确日志字段名随厂商而异，写卡时核对。
- 隧道信号：IPv4 协议号 41、GRE（47）、UDP 3544/4500 与 `2002::/16`、`2001::/32` 目的前缀。
- 误报边界一：Windows/macOS 在启用 IPv6 但无路由器时仍生成链路本地地址，DAD 正常。
- 误报边界二：路由器冗余协议的合法 RA 与规划的 SLAAC 前缀不应告警；RA Guard 在三层接口上不覆盖跨路由注入；合法 IPv6 过渡与站点间隧道需与资产台账对照。
- ATT&CK ID：写卡时核对（本批逐条映射未核对，避免写入未确认编号）。

## 来源与许可

- 来源：vanhauser-thc/thc-ipv6（https://github.com/vanhauser-thc/thc-ipv6），固定提交 `477fa5b9fba07c30310e3d8bd9b059ff88e23e61`，许可 GNU AGPL v3（[上游原文/thc-ipv6/LICENSE](上游原文/thc-ipv6/LICENSE)）。
- 来源：IETF RFC 4861（https://www.rfc-editor.org/rfc/rfc4861.html）与 RFC 4862（https://www.rfc-editor.org/rfc/rfc4862.html），许可见 RFC 文档版权条款。
- 取得时间：2026-12-24；AGPL 与 RFC 上游独立归档，不并入自写 MIT 内容。
- 适用条件：RFC 用于协议机制核对；thc-ipv6 仅静态摘录用于识别攻击面与构造检测条件，不编译、不在非授权网络运行，不复制二进制或 vendor 代码。
- 证据状态：静态摘录。
