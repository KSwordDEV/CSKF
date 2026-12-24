# 蜂窝核心

本目录整理 4G/5G 核心网协议、身份与鉴权、核心网配置、网络切片与 O-RAN 开放接口、SIM/eSIM/RSP/OTA 的机制与配置拆解材料。内容基于公开上游源码静态核对与标准条款注释，面向授权隔离靶场的协议分析、配置核对与检测字段设计；不接真实公网或运营商网络，不对第三方部署执行测试。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [机制长文/](机制长文/README.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->

## 范围与边界

- 用户面与控制面协议：GTPv1-U、GTPv2-C、PFCP（N4）的 TEID/SEID、会话流程与 `tshark` 过滤字段。
- 身份与鉴权：SUCI/ECIES、5G HE AKA/EPS-AKA、IMSI Catcher 原理；复现仅限屏蔽室与自建核心网。
- 配置与切片：Open5GS 2.7.x `amf.yaml`/`smf.yaml`/`upf.yaml` 占位符拆解；S-NSSAI/NSI 隔离、近实时 RIC E2AP 与 F1/NG 开放接口。
- SIM/eSIM：ISO/IEC 7816-4、USIM/ISIM、GSMA SGP.02/22/32 RSP、OTA SMS-SB/APDU 与手机号绑定底层原理。

## 相关导航

- [网络流量总览](../README.md)
- [上游原文说明](上游原文/README.md)
- [RED-HANDOFF](../../../RED-HANDOFF.md)
