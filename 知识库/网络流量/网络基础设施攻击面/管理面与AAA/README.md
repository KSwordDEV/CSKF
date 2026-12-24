# 管理面与 AAA

本目录保存网络设备管理面协议与 AAA（认证、授权、计费）机制材料，覆盖 NETCONF/RESTCONF/gNMI/YANG 只读查询，以及 TACACS+、RADIUS 与 FreeRADIUS/tac_plus 配置核对。内容面向授权实验环境与自备设备的静态分析与检测规则编写，不连接真实生产设备。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [NETCONF_RESTCONF_gNMI只读代码卡.md](NETCONF_RESTCONF_gNMI只读代码卡.md)
- [TACACS与RADIUS机制及配置拆解.md](TACACS与RADIUS机制及配置拆解.md)

<!-- kb-navigation:end -->

## 阅读顺序

1. 先读 [NETCONF/RESTCONF/gNMI 只读查询代码卡](NETCONF_RESTCONF_gNMI只读代码卡.md)，核对管理面协议端口、YANG 模型片段、只读请求与 401/403 鉴权失败分支。
2. 再读 [TACACS+ 与 RADIUS 机制及配置拆解](TACACS与RADIUS机制及配置拆解.md)，对照 RFC 8907/2865/3579/5080 与 FreeRADIUS 3.2.9、tac_plus F4.0.4.28 的配置字段。
3. 查遥测与流导出时读 [设备遥测与流导出配置拆解](设备遥测与流导出配置拆解.md)（B-DEEP-080），核对 gNMI streaming/MDT、NetFlow v9/IPFIX 模板与 sFlow 采样导出配置及基线观测。
4. 原文、固定提交与校验值见 [上游原文清单](上游原文/README.md)。

## 相关导航

- [网络基础设施攻击面](../README.md)
- [管理端口开放探测](../命令卡/管理端口开放探测.md)
- [管理面 HTTP 响应与标题检查](../命令卡/管理面HTTP响应与标题检查.md)
- [边界设备与虚拟化管理面](../../../网络流量/防守检查命令卡/边界设备与虚拟化管理面.md)
- [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)

## 来源与许可

- 目录文字与组织为项目原创补写，采用 MIT 许可；引用的 RFC 官方 HTML 按 IETF 文档版权条款独立归档，openconfig/gnmi 为 Apache-2.0，facebook/tac_plus 为 MIT，FreeRADIUS 3.2.9 为 GPLv2 且独立归档、不并入自写 MIT 内容。
- 取得时间：2026-12-24。
