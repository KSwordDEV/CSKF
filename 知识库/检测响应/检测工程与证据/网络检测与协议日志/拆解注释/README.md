# H3 拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的 Suricata 配置/内置事件规则、Zeek 核心协议脚本以及 Community ID / JA3 扩展脚本进行逐段中文拆解，所有行号均与固定提交归档文件核验一致。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [Suricata 规则与配置拆解](Suricata规则与配置拆解.md) | `suricata/suricata.yaml.in`、`http-events.rules`、`tls-events.rules`、`dns-events.rules` | `eve-log`、`community-id`、`app-layer`、`stream` 配置项及 `app-layer-event`/`flowint` 规则语法 |
| [Zeek 连接、DNS 与 TLS 脚本拆解](Zeek连接DNS与TLS脚本拆解.md) | `zeek/conn_main.zeek`、`zeek/dns_main.zeek`、`zeek/ssl_main.zeek` | `Conn::Info`/`DNS::Info`/`SSL::Info` 结构、`conn_state` 状态机与 `&priority` 写日志顺序 |
| [Community ID 与 JA3 指纹扩展拆解](CommunityID与JA3指纹扩展拆解.md) | `zeek-community-id/main.zeek`、`ja3/ja3.zeek` | `redef record` 无侵入字段注入与 TLS ClientHello 扩展拼接哈希逻辑 |

<!-- kb-navigation:start -->

- [CommunityID与JA3指纹扩展拆解.md](CommunityID与JA3指纹扩展拆解.md)
- [Suricata规则与配置拆解.md](Suricata规则与配置拆解.md)
- [Zeek连接DNS与TLS脚本拆解.md](Zeek连接DNS与TLS脚本拆解.md)

<!-- kb-navigation:end -->
