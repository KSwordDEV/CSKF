# MAVLink 与飞控安全

本目录覆盖 MAVLink 2 帧格式（0xFD 魔数、incompat_flags、CRC_EXTRA）与消息签名（13 字节签名块、32 字节密钥、时间戳防重放与序号/链路窗口）、`COMMAND_LONG`（76）与 `SERIAL_CONTROL`（126）边界，以及 PX4 / ArduPilot 公开 CVE 与 SITL 测试边界。仅面向离线解析与授权 SITL 实验，不针对真实第三方无人机。

## 目录内容

| 文件/目录 | 说明 | 证据状态 |
| --- | --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 逐行引用 `common.xml`、`pymavlink` 生成器与工具函数、PX4 `v1.15.4` / ArduPilot `Plane-4.6.3` 源码、官方修复补丁与 NVD JSON 的拆解（含 OWASP Drone 分类自写转化与许可说明） | 静态摘录 |
| [检测映射.md](检测映射.md) | 未签名控制命令拦截、系统 ID 白名单、签名时间戳/序号回退与异常 `SERIAL_CONTROL`/`SETUP_SIGNING` 规则及误报边界 | 文档核对 |
| [代码卡/MAVLink签名配置与解析.md](代码卡/MAVLink签名配置与解析.md) | 纯 Python 标准库实现 MAVLink 2 X25 CRC、签名生成/验证、防重放状态机与 SITL 离线审计脚本（5 段拼接，已离线编译与自测验证） | 文档核对 |
| [上游原文/README.md](上游原文/README.md) | 固定 tag/commit 源码、官方修复 `.patch`、NVD JSON、官方签名指南 HTML 与 SHA-256 清单 | 静态摘录 |

## 关联

- 遥测到广播的身份链：[DroneID与RemoteID/机制与源码拆解.md](../DroneID与RemoteID/机制与源码拆解.md)。
- 飞控日志取证（PX4 ULog）：[检测取证/跨载具日志与时间线](../../检测取证/跨载具日志与时间线.md)。

## 来源与许可

本索引采用 MIT 许可，取得时间 2026-12-24；上游代码与文档遵循各自原许可证（BSD-3-Clause、MIT、GPL/LGPL 系列等），独立归档不并入自写 MIT 内容。
