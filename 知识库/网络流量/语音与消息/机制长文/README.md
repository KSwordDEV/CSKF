# 语音与消息 / 机制长文

本目录保存 IMS/VoLTE 与 SIP 注册呼叫机制长文，基于归档 IETF RFC 原文摘录与 3GPP 条款引用整理，面向授权隔离靶场的语音信令分析与检测字段核对。

<!-- kb-navigation:start -->

- [IMS_VoLTE与SIP注册呼叫.md](IMS_VoLTE与SIP注册呼叫.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->

## 阅读顺序与边界

1. [IMS_VoLTE与SIP注册呼叫.md](IMS_VoLTE与SIP注册呼叫.md)：IMS 架构、SIP 注册/呼叫/摘要认证、IMS AKA、VoLTE QCI/5QI 与 AMR、SRTP/DTLS-SRTP、RCS 公开轮廓与 Zeek 观测空白（R-DEEP-045，静态摘录）。
2. 配套配置拆解见 [Asterisk PJSIP 与 WebRTC 媒体配置](../代码卡/Asterisk_PJSIP与WebRTC媒体配置.md)。

所有示例仅使用文档网段、回环地址与尖括号占位符；不写真实用户标识、凭据与运营商地址，不对真实第三方部署执行探测或攻击。

## 相关导航

- [语音与消息总览](../README.md)
- [配置拆解代码卡](../代码卡/README.md)
- [上游原文说明](上游原文/README.md)
