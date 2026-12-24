# 蜂窝核心 / 机制长文

本目录保存蜂窝核心用户面协议、身份与鉴权、网络切片与 O-RAN 开放接口、SIM/eSIM/RSP/OTA 的机制长文。内容基于 Open5GS、o-ran-sc/ric-plt-e2、osmocom/pysim 与 Wireshark 源码静态核对及标准条款注释，面向授权隔离靶场的协议分析与检测字段核对；证据状态见各文末「来源与许可」。

<!-- kb-navigation:start -->

- [4G5G核心网SBA与N2N3.md](4G5G核心网SBA与N2N3.md)
- [PFCP与GTP报文拆解.md](PFCP与GTP报文拆解.md)
- [SIM_eSIM_RSP与OTA机制.md](SIM_eSIM_RSP与OTA机制.md)
- [SS7与SIGTRAN信令安全.md](SS7与SIGTRAN信令安全.md)
- [SUCI_ECIES与IMSI_catcher机制.md](SUCI_ECIES与IMSI_catcher机制.md)
- [网络切片与ORAN安全边界.md](网络切片与ORAN安全边界.md)
- [上游原文/](../上游原文/README.md)
- [上游原文（RFC 归档）](上游原文/README.md)

<!-- kb-navigation:end -->

## 阅读顺序与边界

1. [PFCP与GTP报文拆解.md](PFCP与GTP报文拆解.md)：GTPv1-U TEID、GTPv2-C 会话信令、PFCP SEID 与 `tshark` 过滤字段（R-DEEP-039，文档核对）。
   - 配套架构与接口边界：[4G5G核心网SBA与N2N3.md](4G5G核心网SBA与N2N3.md)：3GPP TS 23.501/23.502 短句静态摘录（Rel-17/18）、SBA 服务授权、AMF/SMF/UPF/UDM 职责、NGAP N2 与 GTP-U N3 校验链及 EPC S1AP/S11/S6a 信任边界（R-DEEP-038，静态摘录；本页引用的 Open5GS 源码归档在本目录 [上游原文/](上游原文/README.md)）。
2. [SUCI_ECIES与IMSI_catcher机制.md](SUCI_ECIES与IMSI_catcher机制.md)：SUCI/ECIES Profile A/B、5G HE AKA/EPS-AKA 与 IMSI Catcher 原理；复现仅限屏蔽室与授权自建核心网（R-DEEP-040，静态摘录）。
3. [网络切片与ORAN安全边界.md](网络切片与ORAN安全边界.md)：S-NSSAI/NSI 隔离、近实时 RIC E2AP 与 F1/NG 开放接口攻击面（R-DEEP-042，静态摘录）。
4. [SIM_eSIM_RSP与OTA机制.md](SIM_eSIM_RSP与OTA机制.md)：ISO/IEC 7816-4、USIM/ISIM、SGP.02/22/32 RSP、OTA SMS-SB/APDU 与手机号绑定底层原理（R-DEEP-043，静态摘录）。
5. [SS7与SIGTRAN信令安全.md](SS7与SIGTRAN信令安全.md)：ITU-T Q.7xx MAP/ISUP/CAP 定位、M3UA/SUA/SCTP（RFC 4666/3868/9260）信任链与公开报告影响条件；与 5G SBA 区分（R-DEEP-044，来源报告）。

所有示例仅使用测试 PLMN、回环/私网/文档网段与尖括号占位符；不写真实凭据、真实 C2/目标地址，不对真实第三方部署执行探测或攻击。

## 相关导航

- [蜂窝核心总览](../README.md)
- [配置拆解代码卡](../代码卡/README.md)
- [上游原文说明](../上游原文/README.md)
