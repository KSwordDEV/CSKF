# 网络流量防守检查命令卡

本目录存放 [BLUE-HANDOFF.md](../../../BLUE-HANDOFF.md) 第二节「防守检查命令卡：Linux、网络与云」中网络与流量相关条目（B-CHK-30 至 B-CHK-33）的静态检查卡。每张卡给出只读、可复制的检查命令、预期输出样例、失败或空结果判据、对应事件与日志字段、来源与许可及证据状态；占位符统一用尖括号，示例仅用文档网段与合成值，不写真实设备、社区串或凭据。

本批卡片证据状态均为「文档核对」：命令、字段与判据对照官方文档与手册页整理，未在真实设备、传感器或靶场运行，未采集实际输出。上线前需按目标发行版、设备型号/软件版本与传感器版本复核参数、字段与输出差异。

## 卡片索引

| 编号 | 检查卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| B-CHK-30 | [防火墙与路由.md](防火墙与路由.md) | iptables/nftables、firewalld/ufw、路由与策略路由、NAT/conntrack、WireGuard/IPsec/隧道与转发开关检查 | 文档核对 |
| B-CHK-31 | [DNS与证书.md](DNS与证书.md) | DNS 记录、DNSSEC 验证与区域校验、解析器配置、服务端证书链/SAN/到期与本机证书巡检 | 文档核对 |
| B-CHK-32 | [网络设备.md](网络设备.md) | Cisco/Junos/华为管理面：管理协议、VTY/SSH/Telnet、AAA、SNMP、日志目标与 NTP 配置检查 | 文档核对 |
| B-CHK-33 | [流量检测健康.md](流量检测健康.md) | Suricata/Zeek 进程与版本、接口丢包、规则集与配置测试、告警输出与健康指标检查 | 文档核对 |
| B-DEEP-078 | [设备配置审计与固件基线.md](设备配置审计与固件基线.md) | 固件镜像结构与离线验签、登录/配置变更/命令执行/文件导出日志字段（含 PAN-OS AUDIT 特殊字段释义）与版本/规范化配置哈希基线比对 | 文档核对 |
| B-DEEP-081 | [AAA与管理面日志检测映射.md](AAA与管理面日志检测映射.md) | Syslog facility/severity、TACACS+ 命令计费、RADIUS 计费属性、配置变更告警规则与等保留存映射 | 文档核对 |
| B-DEEP-083 | [路由协议变更检测映射.md](路由协议变更检测映射.md) | BGP 邻居/前缀变化、OSPF 邻接与 LSA 刷新、RIB/FIB 与异常下一跳观测及基线规则 | 文档核对 |
| B-DEEP-085 | [二层与VXLAN观测.md](二层与VXLAN观测.md) | BPDU 异常、MAC 漂移、LLDP/CDP 邻接突变、VTEP/VNI 变更与端口安全基线 | 文档核对 |
| B-DEEP-087 | [NTP与PTP时间基线检测.md](NTP与PTP时间基线检测.md) | NTPv4/chrony/NTS 与 PTP 字段基线、时钟偏移对 Kerberos/时间线影响与告警方向 | 文档核对 |
| B-AUDIT-24 | [边界设备与虚拟化管理面.md](边界设备与虚拟化管理面.md) | ASA/FortiOS/NetScaler/Ivanti/GlobalProtect/SonicWall/F5/vCenter 日志类别、暴露与版本基线及登录配置变更告警 | 文档核对 |
| B-AUDIT-25 | [路由协议与分段绕过检测.md](路由协议与分段绕过检测.md) | BGP/OSPF 邻居与路由变更、IPv6 双栈与分段旁路观测、设备字段与隔离验证 | 文档核对 |
| B-AUDIT-26 | [NTP与DNS邮件欺骗检测.md](NTP与DNS邮件欺骗检测.md) | NTP 时间源偏移、DNS rebinding 与 SPF/DKIM/DMARC 邮件头伪造的只读核对 | 文档核对 |
| B-AUDIT-27 | [OT与IoT协议检测.md](OT与IoT协议检测.md) | Modbus/DNP3/BACnet/S7 与 MQTT/CoAP/OPC UA 被动观测、异常读写与未授权主站规则方向 | 文档核对 |

## 使用约定

- 所有命令为只读检查；不修改防火墙规则/路由、不签发或吊销证书、不提交网络设备配置、不重载或更新检测规则、不抓取业务流量载荷；SNMP 查询、TLS 握手与端口探测需在已授权范围与时间窗内执行，原始输出不写入正式文档。
- 占位符（如 `<IFACE>`、`<TARGET_IP>`、`<DOMAIN>`、`<DEVICE_IP>`、`<COMMUNITY>`、`<CONF_PATH>`、`<EVE_JSON>`）按现场替换；凭据从安全渠道运行时输入，不落盘。
- 主机侧 Linux 检查见 `知识库/Linux/防守检查命令卡/`，云侧检查见 `知识库/云与容器/防守检查命令卡/`；通用协作与证据状态规则见 [BLUE-HANDOFF.md](../../../BLUE-HANDOFF.md)。
