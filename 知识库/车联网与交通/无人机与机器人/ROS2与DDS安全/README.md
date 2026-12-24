# ROS 2 与 DDS / SROS 2 安全

本目录覆盖 ROS 1（Noetic XML-RPC Master 与 TCPROS 明文握手）、ROS 2（Humble/Jazzy）DDS/RTPS 参与者与端点发现（SPDP/SEDP）、DDS Security 认证与访问控制插件（CycloneDDS），以及 SROS 2 密钥库、enclave、治理/权限策略 XML 与 SMIME 签名机制。仅用于授权隔离环境配置审计与被动旁路抓包分析。

## 目录内容

| 文件/目录 | 说明 | 证据状态 |
| --- | --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 引用 `ros_comm`、`cyclonedds 0.10.5`、`sros2 0.13.6` 与官方设计文档的源码级拆解（默认 CA 复用、默认 `ALLOW /*` 宽松策略、DENY/ALLOW 规则顺序与 FQN 映射） | 文档核对 |
| [检测映射.md](检测映射.md) | 未授权参与者、权限拒绝日志、异常 topic 频率、证书/密钥库权限与有效期以及 ROS 1 11311 暴露面检测规则与误报边界 | 文档核对 |
| [代码卡/SROS2策略配置.md](代码卡/SROS2策略配置.md) | `sros2_policy_gen.py`（纯标准库）：把 JSON 策略规格转成 `policy.xml` / `permissions.xml` / `governance.xml` 并审计宽松通配（`--strict` 拦截）与规则匹配自检 | 文档核对 |
| [上游原文/README.md](上游原文/README.md) | 固定 commit/tag 源码、XML/XSL 模板、设计文档 HTML 与 SHA-256 清单 | 文档核对 |

## 关联

- 工业现场与车队调度边界：[工业机器人与AGV/检测映射.md](../工业机器人与AGV/检测映射.md)。
- 跨载具日志对齐：[检测取证/跨载具日志与时间线.md](../../检测取证/跨载具日志与时间线.md)。

## 来源与许可

本索引采用 MIT 许可，取得时间 2026-12-24；上游代码遵循 EPL-2.0/EDL-1.0、Apache-2.0、BSD-3-Clause（内嵌文件头）或 CC BY 3.0，独立归档不并入自写 MIT 内容。
