# 铁路 ERTMS/ETCS 与 GSM-R

本目录归档干线铁路 ETCS L1–L3（Eurobalise 报文、Euroradio 电台消息、RBC 会话）与 GSM-R 相关机制、上游解析源码与检测映射。仅用于授权台架与离线样本研究，不提供应答器伪造、电台注入或无线干扰方法。

## 文件列表

| 文件/目录 | 用途 | 证据状态 |
| --- | --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | Eurobalise SUBSET-036 报文编码/校验、ETCS 应用层与 RBC 会话消息结构、`subset36` 与 `etcs-wireshark` 源码拆解 | 静态摘录 |
| [检测映射.md](检测映射.md) | 报文解析错误、无线鉴权与 RBC 会话异常、频谱基线观测的字段判据、行为链 E1～E6 与误报边界（含上游缺口说明） | 静态摘录 |
| [上游原文/README.md](上游原文/README.md) | `subset36`（commit `54a01650104bf090ddebe7c624b06492745186fc`）与 `etcs-wireshark`（commit `e7d6189a7370d552074f6805c485cf758fa77f1e`）归档说明、许可与校验值 | 静态摘录 |

## 相邻入口

- 城市轨交 CBTC 移动闭塞与 DCS 观测：[../CBTC/README.md](../CBTC/README.md)。
