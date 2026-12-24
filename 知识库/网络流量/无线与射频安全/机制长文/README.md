# 无线与射频安全 / 机制长文

本目录保存无线认证、加密与接入控制机制长文，内容基于公开标准、IETF RFC 与 hostap 2.11 源码静态核对，面向授权靶场分析与检测规则开发。

<!-- kb-navigation:start -->

- [802.11ax_be与WPA3_SAE.md](80211ax_be与WPA3_SAE.md)
- [8021X_EAP_EAPOL与RADIUS.md](8021X_EAP_EAPOL与RADIUS.md)
- [OWE与PMF80211w.md](OWE与PMF80211w.md)
- [WIDS_WIPS与RogueAP机制.md](WIDS_WIPS与RogueAP机制.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->

## 阅读顺序

1. 先读 [802.11ax/be 与 WPA3-SAE](80211ax_be与WPA3_SAE.md)，了解 802.11ax/be 的 OFDMA、TWT、6 GHz、MLO 与 SAE 认证。
2. 再看 [OWE 与 PMF 802.11w](OWE与PMF80211w.md)，对照开放加密、SA Query 与 WPA3-Enterprise 192-bit。
3. 最后读 [802.1X/EAP/EAPOL 与 RADIUS](8021X_EAP_EAPOL与RADIUS.md)，补齐企业接入的 EAPOL、EAP-TLS/TEAP、RADIUS 与 RadSec 时序。
4. 防护侧补充：[WIDS/WIPS 与 Rogue AP 机制](WIDS_WIPS与RogueAP机制.md)（Kismet 告警源码、传感器布点、主动遏制边界与 RSSI/TDoA 定位，R-DEEP-035，来源报告）。

## 相关导航

- [无线与射频安全总览](../README.md)
- [无线命令卡](../命令卡/无线命令卡/README.md)
- [配置拆解代码卡](../代码卡/README.md)
- [上游原文说明](上游原文/README.md)
