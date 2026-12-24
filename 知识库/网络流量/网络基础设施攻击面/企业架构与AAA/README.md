# 企业架构与 AAA

本目录保存企业 DMZ/多层分段架构、网络准入控制（NAC / IEEE 802.1X / EAP-TLS / 动态 VLAN / MAB / RADIUS CoA）与堡垒机/PAM 特权运维路径的机制拆解、配置样例、只读核对命令与检测映射材料。内容仅用于授权环境的静态核对、基线评审与隔离实验设计，不在生产设备上执行准入绕过、RADIUS 阻断或 SSH 端口转发滥用验证。

## 卡片列表

| 编号 | 文档 | 内容要点 | 证据状态 |
| --- | --- | --- | --- |
| B-DEEP-088 | [NAC与8021X机制.md](NAC与8021X机制.md) | DMZ/多层分段与 AAA 边界、802.1X-2020 PAE 与受控端口、EAP-TLS/EAP-TLS 1.3 与 RADIUS 分片封装、动态 VLAN（RFC 2868）、MAB 信任边界、Critical VLAN 与 CoA（RFC 5176）；FreeRADIUS 与 Cisco 配置拆解及规则方向 | 文档核对 |
| B-DEEP-089 | [堡垒机与PAM运维路径.md](堡垒机与PAM运维路径.md) | 会话录制、凭据代填与轮换、PTY 命令审计局限、OpenSSH 端口转发与 `PermitOpen`/`GatewayPorts`/`authorized_keys` 限制、分段绕过审计条件、隔离拓扑验证设计（未实测）与跨源关联规则 | 文档核对 |
| R-DEEP-117 | [SASE_SDWAN_ZTNA架构边界.md](SASE_SDWAN_ZTNA架构边界.md) | NIST SP 800-207 的 PE/PA/PEP 与控制面/数据面分离、CSA SDP 1.0 官方落地页边界、SD-WAN/ZTNA/SASE 语义对照、OpenZiti 隧道与身份/会话绑定、策略交集、检测信号与核对清单 | 静态摘录 |

## 相关导航

- [网络基础设施攻击面](../README.md)
- [管理面与 AAA](../管理面与AAA/README.md)（NETCONF/RESTCONF/gNMI、TACACS+ 与 RADIUS 协议及配置拆解）
- [AAA 与管理面日志检测映射](../../防守检查命令卡/AAA与管理面日志检测映射.md)（Syslog/TACACS+/RADIUS 字段与告警规则）
- [OpenSSH 认证通道与权限隔离边界](../../远程访问/OpenSSH认证通道与权限隔离边界/机制与源码拆解.md)

## 来源与许可

- 本目录 README 与自写卡片为项目原创补写，采用 MIT 许可；引用的 RFC 按 IETF Trust 文档版权条款，OpenSSH 按 BSD 许可证，FreeRADIUS `raddb` 摘录为 GPLv2 独立引用，IEEE 标准与厂商文档版权归原权利方；[SASE_SDWAN_ZTNA架构边界.md](SASE_SDWAN_ZTNA架构边界.md) 另引用 NIST SP 800-207、OpenZiti 文档（Apache-2.0）与 CSA SDP 1.0 落地页，均独立归档，不并入自写 MIT 内容。
- 取得时间：2026-12-24。证据状态：`文档核对`（NAC/PAM 卡）与 `静态摘录`（SASE/SD-WAN/ZTNA 卡）。
