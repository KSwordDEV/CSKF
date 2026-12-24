# IPv6 与基础服务

本目录保存 IPv6 邻居发现（ND）、路由器通告（RA）、无状态地址自动配置（SLAAC）、RA 内 DNS 选项（RDNSS/DNSSL）与 DHCPv6 的安全机制与防护配置拆解材料。内容基于 IETF RFC 官方 HTML 与固定提交的 radvd、dhcpcd 源码静态核对，仅用于授权隔离环境与防御规则编写，不执行伪造 RA/NA/DHCPv6 报文或网络扫描。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [IPv6_ND与RA安全机制.md](IPv6_ND与RA安全机制.md)

<!-- kb-navigation:end -->

## 阅读顺序

1. 先读 [IPv6 ND 与 RA 安全机制](IPv6_ND与RA安全机制.md)（R-DEEP-113），核对 RFC 4861/4862/8415/6106/8106 的字段与状态，以及 RA Guard（RFC 6105）、DHCPv6-Shield（RFC 7610）和 SAVI/ND Snooping（RFC 7039）的边界与双栈隔离差异。
2. 结合 [分段绕过与 IPv6（R-AUDIT-36）](../分段绕过与IPv6/README.md) 阅读其攻击面与分片绕过部分；本卡与其共用 RFC 4861/4862 快照，不重复归档。
3. 日常只读排查见 [IPv6 地址路由与连通性检查](../命令卡/IPv6地址路由与连通性检查.md)；上游出处、许可与哈希见 [上游原文清单](上游原文/README.md)。

## 相关导航

- [DNS 服务器配置与解析边界（B-DEEP-086）](DNS服务器配置与解析边界.md)（BIND 9.20 / NSD / Unbound 的 TSIG 动态更新、AXFR/IXFR ACL、缓存投毒防线与 DNSSEC 验证链拆解）
- [网络基础设施攻击面](../README.md)
- [二层与叠加](../二层与叠加/README.md)
- [路由协议安全](../路由协议安全/README.md)
- [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)

## 来源与许可

- 目录文字与组织为项目原创补写，采用 MIT 许可。
- 第三方材料独立归档，不并入自写 MIT 内容：radvd（BSD 风格带广告条款，`COPYRIGHT`）、dhcpcd（ISC，`LICENSE`）与 IETF RFC HTML（遵循 IETF Trust 版权与使用条款），详见 [上游原文 README](上游原文/README.md)。
- 取得时间：2026-12-24。证据状态为 `文档核对`。
