# 协议密码机制

本目录收录协议层的密码机制拆解，对应 RED-HANDOFF R-DEEP-136，补 Kerberos/WPA3/GSM/LoRaWAN 的协议密码层，供防守侧 B-IDN-02、B-NET-05、B-RF-03 对应检测卡引用。

| 文件 | 内容 | 证据状态 |
| --- | --- | --- |
| [Kerberos-WPA-GSM-LoRaWAN.md](Kerberos-WPA-GSM-LoRaWAN.md) | Kerberos AES-CTS 与 FAST、WPA3/SAE Hunting-and-Pecking、GSM A5/1–A5/3、LoRaWAN 1.0.4/1.1 AES-128 CMAC 的机制、检测观测与核对清单 | `静态摘录` |
| [上游原文/README.md](上游原文/README.md) | RFC 4120/6113 与 krb5、hostap、libosmocore、lorawan 的源文件、固定提交、许可与逐文件哈希 | `静态摘录` |

上游原文含 GPL-2.0-or-later 的 `libosmocore`，独立归档、不并入自写 MIT 内容；CC/IETF/BSD/MIT 材料各自保留许可与署名。IEEE 802.11i/802.11ax、3GPP TS 35.x 与 LoRaWAN 规范正文未归档。
