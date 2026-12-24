# 无线与射频安全 / 案例与复现边界

本目录汇总 Wi-Fi 公开安全案例的对照分析与授权复现边界说明。重点区分 WPA2/WPA3/WPS 各攻击成立的协议版本与配置前提、实际影响、恢复措施与失败分支；所有材料仅面向自有设备与隔离靶场，不提供针对真实第三方无线网络的攻击步骤，不写入真实凭据。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [WiFi公开案例对照.md](WiFi公开案例对照.md)

<!-- kb-navigation:end -->

## 内容索引

- [WiFi公开案例对照.md](WiFi公开案例对照.md)（R-DEEP-037，来源报告）：按 KRACK（密钥重装）、Dragonblood（SAE 资源消耗/计时侧信道与过渡模式降级）、WPS Pixie Dust 与 PIN 在线爆破、PMKID 四类公开研究对照版本前提、影响、授权边界与恢复措施，并汇总 [WPA离线测试](../命令卡/无线命令卡/WPA离线测试.md)（R-RF-04）与 [WPS测试](../命令卡/无线命令卡/WPS测试.md)（R-RF-05）的失败分支字符串与排查方向。

## 上游原文说明

- [上游原文/README.md](上游原文/README.md)：归档 `krackattacks-scripts`、`pixiewps` 与 `dragondrain-and-time` 的测试脚本/源码文件及各自许可文本（BSD 2-Clause、GPL-3.0、GPL-2.0-or-later），均独立归档，不并入自写 MIT 内容。
- 上游脚本会向无线接口发包或拉起自带 `hostapd`，未在本机执行；离线阅读源码可核对参数、默认阈值与退出码，但实际射频效果仍需在屏蔽环境或自有实验 AP 上验证。

## 相关导航

- [无线与射频安全总览](../README.md)
- [无线机制长文](../机制长文/README.md)
- [无线命令卡索引](../命令卡/无线命令卡/README.md)
