# Uptane 与车端 OTA

本目录归档 Uptane 2.1.0 车端 OTA 标准机制与 python-tuf v7.0.1 差异对照，仅用于离线静态核对与隔离实验台设计，不部署仓库、不生成签名密钥、不接真实车辆。

- [机制与源码拆解.md](机制与源码拆解.md)：Director/Image 双仓库、Primary/Secondary ECU 与构建期预置、`release counter`/`hardware identifier`、完整/部分验证、冻结与回滚判据（静态摘录）。
- [与TUFv7.0.1差异对照.md](与TUFv7.0.1差异对照.md)：双仓库、委托、验证层级、自定义字段、车辆清单、安全时间与版本判据的逐项差异及复用边界（静态摘录）。
- [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：Uptane 2.1.0 标准/最佳实践与 python-tuf v7.0.1 关键源码归档。

关联阅读：库内 [Uptane与TUF分发元数据](../../../网络流量/IoT与OT安全/OTA与更新信任/Uptane与TUF分发元数据.md)、[TUF元数据验证与更新边界](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/README.md)、[设备端更新包与回滚](../../../网络流量/IoT与OT安全/OTA与更新信任/设备端更新包与回滚/README.md)、[车端 OTA 验签与防降级代码卡](../代码卡/OTA验签与防降级校验.md)。
