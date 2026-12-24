# STIX 与 TAXII

本目录保存 OASIS STIX 2.1 数据模型、TAXII 2.1 传输机制、STIX Patterning 向 Sigma/YARA/Suricata 的规则转换，以及 TAXII 客户端配置与同步检测映射。与 `威胁狩猎/情报运营/` 的 MISP 专题对照，补标准化情报表达、传输与消费侧。

## 卡片列表

| 文件 | 用途 | 对应条目 | 证据状态 |
| --- | --- | --- | --- |
| [STIX2.1数据模型.md](STIX2.1数据模型.md) | STIX 2.1 的 SDO/SRO/SCO/Marking/Bundle 结构、Indicator/Observed Data 字段与离线结构校验脚本 | B-DEEP-145 | 文档核对 |
| [STIX2.1检测转换配置拆解.md](STIX2.1检测转换配置拆解.md) | STIX Patterning 到 Sigma/YARA/Suricata 字段映射、bundle 结构与转换校验脚本、合成 fixture | B-DEEP-146 | 文档核对 |
| [TAXII2.1传输机制.md](TAXII2.1传输机制.md) | TAXII 2.1 Discovery/Collection/Objects/Manifest API、分页与 HTTP 状态、增量拉取脚本 | B-DEEP-147 | 文档核对 |
| [TAXII客户端配置与检测映射.md](TAXII客户端配置与检测映射.md) | TAXII 客户端固定字段配置、轮询/增量/去重/退避、认证失败与断连日志字段、告警规则方向 | B-DEEP-148 | 文档核对 |

## 相关入口

- [MISP 情报运营检测映射](../../威胁狩猎/情报运营/检测映射.md)
- [情报运营同步审计注释](../../威胁狩猎/情报运营/拆解注释/05-同步审计与检测导出注释.md)
- [Sigma 与 YARA 规则拆解](../../检测工程与证据/Sigma与YARA规则拆解/机制与源码拆解.md)
- [CTI 流程与需求规划](../CTI流程与需求规划/情报流程与分级.md)
- [IOC 管理与生命周期](../IOC管理与生命周期/指标生命周期与检测映射.md)

## 来源与许可

- 本 README 为项目自写导航说明，采用 MIT；取得时间 2026-12-24。
