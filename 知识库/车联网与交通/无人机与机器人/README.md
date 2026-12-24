# 无人机与机器人

本目录归档无人机（MAVLink 飞控链路、DroneID / Remote ID 身份广播）与机器人/AGV（ROS 1 / ROS 2 / DDS 中间件、SROS 2 权限、车队调度与工业控制边界）的安全机制拆解、代码卡与检测映射。默认前提：仅做被动只读观测、离线样本解析与授权 SITL/隔离环境验证。

## 子目录

| 子目录 | 范围 | 核心文件 |
| --- | --- | --- |
| [MAVLink与飞控/README.md](MAVLink与飞控/README.md) | MAVLink 2 签名、防重放、`SERIAL_CONTROL`/`COMMAND_LONG` 边界与公开 CVE 核对（仅 SITL 边界） | [机制与源码拆解.md](MAVLink与飞控/机制与源码拆解.md)、[代码卡](MAVLink与飞控/代码卡/MAVLink签名配置与解析.md)、[检测映射.md](MAVLink与飞控/检测映射.md) |
| [DroneID与RemoteID/README.md](DroneID与RemoteID/README.md) | OpenDroneID 广播、Wi-Fi Beacon/NAN 封装、DJI 专有 DroneID 逆向样本与网络 RID 边界 | [机制与源码拆解.md](DroneID与RemoteID/机制与源码拆解.md)、[检测映射.md](DroneID与RemoteID/检测映射.md) |
| [ROS2与DDS安全/README.md](ROS2与DDS安全/README.md) | ROS 1/ROS 2、DDS/RTPS 发现、DDS Security 认证/访问控制与 SROS 2 证书权限策略 | [机制与源码拆解.md](ROS2与DDS安全/机制与源码拆解.md)、[代码卡](ROS2与DDS安全/代码卡/SROS2策略配置.md)、[检测映射.md](ROS2与DDS安全/检测映射.md) |
| [工业机器人与AGV/README.md](工业机器人与AGV/README.md) | OPC UA / MQTT、示教器与 PLC 边界、Open-RMF 车队调度接口与检测映射 | [检测映射.md](工业机器人与AGV/检测映射.md) |

## 关联目录

- 跨载具日志时间线与脱敏取证：[../检测取证/README.md](../检测取证/README.md)。
- 频谱与无线只读监测：[频谱监测.md](../../射频检测卡/频谱监测.md)（B-RF-08）与 [SDR接收.md](../../网络流量/无线与射频安全/命令卡/无线命令卡/SDR接收.md)（R-RF-14）。

## 来源与许可

本索引文字采用项目 MIT 许可，取得时间 2026-12-24；各子目录正文与第三方上游原文遵循各自标注的许可证。
