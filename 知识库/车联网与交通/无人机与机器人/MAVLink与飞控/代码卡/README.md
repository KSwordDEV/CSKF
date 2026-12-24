# MAVLink 代码卡

- [MAVLink签名配置与解析.md](MAVLink签名配置与解析.md)：`mavlink_sign_guard.py`（纯标准库离线脚本），实现 MAVLink 2 帧构造/CRC 校验、消息签名与验签、时间戳窗口防重放、系统 ID 白名单和 `SERIAL_CONTROL`/`COMMAND_LONG`/`SETUP_SIGNING` 语义审计。包含 `--selftest` 离线自测与 `--frames`/`--key-file` 离线文件审计模式。证据状态：`文档核对`（未在真实 SITL 链路联跑，仅做离线脚本与字节一致性核对）。

## 关联

- [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[上游原文说明](../上游原文/README.md)。

## 来源与许可

本索引采用 MIT 许可，取得时间 2026-12-24。
