# VoIP 命令卡

本目录收录 SIP/VoIP 授权测试命令卡，当前覆盖服务发现、分机枚举、信令抓包核对以及语音 VLAN 与 SCTP 承载探测；仅用于授权自有 PBX、隔离靶场或书面授权系统，不针对真实运营商、办公生产 VLAN 或第三方系统测试。

## 卡片索引

| 编号 | 卡片 | 主题 | 证据状态 |
| --- | --- | --- | --- |
| R-KALI-107 | [SIP服务发现与分机枚举](SIP服务发现与分机枚举.md) | `svmap` 发现 SIP 服务器、`svwar` 枚举分机与认证需求 | 文档核对 |
| R-KALI-110 | [VoIP二层与SCTP探测](VoIP二层与SCTP探测.md) | nmap/sctpscan SCTP 探测（`-Z` 关闭外发上报）与 voiphopper 语音 VLAN/MAC 变更及清理回滚 | 文档核对 |

## 相关导航

- [语音与消息总览](../../README.md)
- [机制长文：IMS、VoLTE 与 SIP 注册呼叫](../../机制长文/IMS_VoLTE与SIP注册呼叫.md)
- [检测验证卡：短信诈骗与 VoLTE 异常观测](../../检测验证卡/短信诈骗与VoLTE异常观测.md)
- [命令卡目录](../README.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [SIP服务发现与分机枚举.md](SIP服务发现与分机枚举.md)
- [VoIP二层与SCTP探测.md](VoIP二层与SCTP探测.md)

<!-- kb-navigation:end -->
