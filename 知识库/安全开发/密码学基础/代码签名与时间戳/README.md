# 代码签名与时间戳

本目录拆解 Windows Authenticode、Apple codesign/notarization、Linux 容器镜像签名（cosign）与 RFC 3161 时间戳的签名对象、验证链和失败边界，并给出主机与供应链侧的可观测字段。

- [机制与源码拆解.md](机制与源码拆解.md)：签名封装结构、RFC 3161 TSP、`WinVerifyTrust`、Apple 代码签名与公证、cosign 签名包与时间戳验证链。
- [检测映射.md](检测映射.md)：签名验证结果、证书/时间戳字段、日志事件、误报边界与 ATT&CK 映射。
- [上游原文/README.md](上游原文/README.md)：cosign `v3.1.7` 与 RFC 3161 固定快照、SHA-256 清单和许可说明。

相关入口：[密码学基础](../README.md)、[证书身份与运维](../../../身份权限/证书身份与运维/README.md)、[写作规范](../../../../项目文档/写作规范.md)。

<!-- kb-navigation:start -->

- [检测映射.md](检测映射.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
