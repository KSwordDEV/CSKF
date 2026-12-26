# 语音与消息

本目录整理 IMS/VoLTE、SIP 注册呼叫、RCS 公开轮廓与 Asterisk PJSIP/WebRTC 配置拆解材料。内容基于归档 IETF RFC 原文、3GPP 条款引用与 Asterisk 20.9.3 上游样本静态核对，面向授权隔离靶场的语音信令分析、配置核对与检测字段设计；不接真实运营商 IMS，不对第三方 SIP 系统测试。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)
- [机制长文/](机制长文/README.md)

<!-- kb-navigation:end -->

## 范围与边界

- 机制：IMS 架构与 CSCF/HSS/AS 角色、SIP REGISTER/INVITE/事务/摘要认证、IMS AKA 与 P-CSCF 安全协商。
- 媒体：VoLTE QCI/5QI 与 AMR 概述、SRTP（RFC 3711）、DTLS-SRTP（RFC 5764）；RCS（GSMA RCC.07）仅公开轮廓。
- 配置：Asterisk 20.9.3 `pjsip.conf`/`extensions.conf`/`rtp.conf` 的 WebRTC 与普通 PJSIP 对照字段注释及校验方式。
- 命令卡：授权隔离靶场内的 SIP 服务发现与分机枚举（`svmap`/`svwar`），只记录文档核对与失败分支。
- 证据状态：机制长文为静态摘录，配置卡与命令卡为文档核对；3GPP 规范全文未归档、仅条款引用，GSMA RCC.07 未取得。

## 相关导航

- [网络流量总览](../README.md)
- [上游原文说明（机制长文）](机制长文/上游原文/README.md)
- [上游原文说明（代码卡）](代码卡/上游原文/README.md)
- [RED-HANDOFF](../../../RED-HANDOFF.md)
