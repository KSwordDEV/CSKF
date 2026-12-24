# OTA 与合规

本目录归档车端 OTA 分发标准、验签与防降级代码卡及检测映射，仅用于离线静态核对与隔离实验台设计，不接真实车辆或生产 OTA 服务。

## 子目录

- [Uptane与车端OTA/README.md](Uptane与车端OTA/README.md)：Uptane 2.1.0 双仓库/Primary-Secondary/完整与部分验证机制及与 python-tuf v7.0.1 差异对照（静态摘录）。
- [代码卡/README.md](代码卡/README.md)：车端 OTA 验签与防降级校验代码卡与 OpenSSL 3.5.0 上游原文（文档核对）。
- [法规与合规/README.md](法规与合规/README.md)：UNECE R155/R156 对照、ISO/SAE 21434 TARA 要点与只读合规证据检查卡（静态摘录 / 文档核对）。

## 检测映射

- [检测映射.md](检测映射.md)：验签失败、版本/计数器回退、写入窗口日志字段与 Uptane/启动链旁证（文档核对）。

关联阅读：[设备端更新包与回滚机制](../../网络流量/IoT与OT安全/OTA与更新信任/设备端更新包与回滚/README.md)、[Uptane与TUF分发元数据](../../网络流量/IoT与OT安全/OTA与更新信任/Uptane与TUF分发元数据.md)。
