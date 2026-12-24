# H3：网络检测与协议日志

本专题系统拆解网络入侵检测与协议日志分析两大开源支柱——**Suricata**（基于流重组、应用层解析与粘性缓冲区的规则告警引擎）与 **Zeek**（事件驱动的协议解析与结构化连接/协议日志框架），并剖析 **Community ID** 跨传感器流关联与 **JA3** TLS 客户端指纹的 Zeek 扩展实现，最后梳理加密流量、分片重组与旁路镜像丢包带来的规避面与补盲方案。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | Suricata 粘性缓冲区/流重组/EVE、Zeek 事件架构与协议日志、Community ID/JA3 及网络规避面 |
| [拆解注释索引](拆解注释/README.md) | 三个逐段中文源码与配置拆解入口 |
| [Suricata 规则与配置拆解](拆解注释/Suricata规则与配置拆解.md) | `suricata.yaml.in`、`http-events.rules`、`tls-events.rules`、`dns-events.rules` 行号注释 |
| [Zeek 连接、DNS 与 TLS 脚本拆解](拆解注释/Zeek连接DNS与TLS脚本拆解.md) | `conn_main.zeek`、`dns_main.zeek`、`ssl_main.zeek` 字段与事件优先级拆解 |
| [Community ID 与 JA3 指纹扩展拆解](拆解注释/CommunityID与JA3指纹扩展拆解.md) | `zeek-community-id/main.zeek` 与 `ja3/ja3.zeek` 的 `redef record` 扩展机制 |
| [检测映射](检测映射.md) | 常见攻击流量特征（C2、DNS 隧道、横向 SMB/Kerberos）在 Suricata/Zeek/Sigma 间的映射 |
| [上游原文清单](上游原文/README.md) | 13 个固定提交归档文件、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../../参考资料/来源说明/红队与对抗/网络检测与协议日志.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [Suricata 流量检测](../../Suricata流量检测/README.md)
- [网络入侵检测](../../网络入侵检测/README.md)
- [H2：Sigma 与 YARA 规则拆解](../Sigma与YARA规则拆解/README.md)
- [H4：遥测覆盖与盲区](../遥测覆盖与盲区/README.md)

## 证据状态

- **静态阅读与源码核验**：本专题归档的 Suricata 规则/配置模板与 Zeek/Community ID/JA3 脚本均按固定 Git 提交拉取并完成 SHA-256 校验，行号与符号均经静态核验。
- **未执行声明**：未在本机抓包或回放真实攻击 PCAP，未部署 Suricata/Zeek 实时旁路传感器。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
