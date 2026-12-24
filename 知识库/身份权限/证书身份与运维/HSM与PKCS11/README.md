# HSM 与 PKCS#11

本目录面向「硬件安全模块（HSM）与 PKCS#11 接口」专题，拆解 PKCS#11 v2.40/v3.0 的槽位、会话、对象与属性模型，并对照 SoftHSMv2 2.6.1 与 OpenSC 0.25.0 的固定源码，覆盖 FIPS 140-3 Level 2/3 边界与 `pkcs11-tool` 检查方法。

- [机制与源码拆解.md](机制与源码拆解.md)：PKCS#11 调用模型、会话与登录状态、对象属性与敏感/可提取规则、SoftHSM/OpenSC 源码对照、FIPS 边界与观测清单。
- [上游原文/README.md](上游原文/README.md)：SoftHSMv2 2.6.1、OpenSC 0.25.0 固定源码、SHA-256 清单与许可说明。

相关入口：[证书身份与运维](../README.md)、[密码学基础](../../../安全开发/密码学基础/README.md)、[写作规范](../../../../项目文档/写作规范.md)。

<!-- kb-navigation:start -->

- [机制与源码拆解.md](机制与源码拆解.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
