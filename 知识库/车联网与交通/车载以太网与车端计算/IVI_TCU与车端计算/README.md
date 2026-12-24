# IVI_TCU 与车端计算

本目录归档 IVI/Android Automotive OS 与 TCU/Telematics 的机制拆解、配置边界和检测映射，仅用于离线静态核对与隔离实验台设计，不连接真实车机、eUICC 或生产 TSP。

- [IVI与AAOS机制.md](IVI与AAOS机制.md)：AOSP 14/15 `CarService` 权限断言、`Vehicle HAL` AIDL 属性与读写校验、车控权限与调试端口基线（静态摘录）。
- [TCU与Telematics机制.md](TCU与Telematics机制.md)：eSIM/eUICC 配置权限、TLS/MQTT 后端证书校验与 ACL、调试端口关闭基线（静态摘录）。
- [检测映射.md](检测映射.md)：权限拒绝、属性写校验、eSIM 变更、证书失败、MQTT 匿名/ACL 与调试面开启的观测字段和误报边界。
- [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：AOSP Car 14/15、Vehicle HAL AIDL、Mosquitto v2.1.4 与 Android `EuiccManager` 官方参考页归档及逐文件校验值。

关联阅读：[Android 权限模型](../../../移动安全/安卓/权限模型/README.md)、[Mosquitto 消息代理解析与 ACL 边界](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/机制与源码拆解.md)。
