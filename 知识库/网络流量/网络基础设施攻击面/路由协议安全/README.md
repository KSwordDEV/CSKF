# 路由协议安全

本目录保存 BGP、RPKI/ROV、OSPF 与 IS-IS 的协议机制、认证方式、LSDB 字段与复现边界材料。内容基于 IETF RFC 与固定提交的开源 RPKI 校验器源码静态核对，仅用于授权隔离环境与防御检测规则编写，不对公网对等体或真实前缀发布路由。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [BGP机制与劫持复现边界.md](BGP机制与劫持复现边界.md)
- [OSPF与ISIS认证及LSDB机制.md](OSPF与ISIS认证及LSDB机制.md)
- [RPKI与ROV校验配置拆解.md](RPKI与ROV校验配置拆解.md)

<!-- kb-navigation:end -->

## 阅读顺序

1. 先读 [BGP 机制与劫持复现边界](BGP机制与劫持复现边界.md)，掌握路径属性、决策过程、TCP MD5/TCP-AO 与前缀劫持/路由泄露差异。
2. 再读 [RPKI 与 ROV 校验配置拆解](RPKI与ROV校验配置拆解.md)，对照 RFC 6480/6811/6810/8210 与 Routinator、RIPE Validator 的配置及只读命令卡。
3. 读 [OSPF 与 IS-IS 认证及 LSDB 机制](OSPF与ISIS认证及LSDB机制.md)，核对 IGP 邻接条件、LSA/LSP 字段与认证差异。
4. 读 [VRRP 与 HSRP 首跳冗余机制](VRRP与HSRP首跳冗余机制.md)，核对虚拟 IP/MAC、优先级抢占、认证差异与网关漂移条件，并附只读命令卡。
5. 原文、固定提交与校验值见 [上游原文清单](上游原文/README.md)。

## 相关导航

- [网络基础设施攻击面](../README.md)
- [管理面与 AAA](../管理面与AAA/README.md)
- [路由协议与分段绕过检测](../../防守检查命令卡/路由协议与分段绕过检测.md)
- [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)

## 来源与许可

- 目录文字与组织为项目原创补写，采用 MIT 许可；引用的 RFC 官方 HTML 按 IETF 文档版权条款独立归档，Routinator 与 RIPE RPKI Validator 3 为 BSD 3-Clause；新增 keepalived（GPL-2.0）与 Scapy（GPL-2.0）上游归档独立存放，不并入自写 MIT 内容。
- 取得时间：2026-12-24。
