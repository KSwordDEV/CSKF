# 工业机器人与 AGV

本目录聚焦工业机器人/AGV 的三层边界：车间现场层 OPC UA / MQTT 与 PLC 接口、示教器（Teach Pendant）与 PLC/安全控制器的模式联锁边界，以及车队调度层（以 Open-RMF `rmf_ros2` 源码为依据的任务竞价、导航/停止回调与互斥资源 topic）。只收录被动观测与只读审计映射，不向 PLC、控制器或调度域发送控制消息。

## 目录内容

| 文件/目录 | 说明 | 证据状态 |
| --- | --- | --- |
| [检测映射.md](检测映射.md) | 控制意图写入来源审计、示教器模式与安全联锁冲突、RMF 任务派发/封道/互斥锁异常、Modbus/MQTT/OPC UA 可用性异常规则与误报边界；汇总既有 B-RF-07、B-HW-08 并说明 B-AUDIT-27 交叉覆盖 | 文档核对 |
| [上游原文/README.md](上游原文/README.md) | `rmf_ros2`（Apache-2.0）`StandardNames.hpp`、`EasyFullControl` 头/源文件与只读 `FleetAdapterNode.cpp` 归档（含未归档 VDA5050 草案的原因说明） | 文档核对 |

## 关联材料

- ROS 2/DDS 通信层安全：[ROS2与DDS安全/机制与源码拆解.md](../ROS2与DDS安全/机制与源码拆解.md)、[ROS2与DDS安全/检测映射.md](../ROS2与DDS安全/检测映射.md)。
- 库内工控既有材料（链接均在 `检测映射.md` 正文中直接给出并核实存在）：OPC UA 安全机制与检测映射、Mosquitto ACL 边界拆解、OT/OPC UA/Modbus 只读命令卡、`CAN异常.md`（B-RF-07）、`资产基线.md`（B-HW-08）。
- 跨设备时间线：[检测取证/跨载具日志与时间线.md](../../检测取证/跨载具日志与时间线.md)。

## 来源与许可

本索引采用 MIT 许可，取得时间 2026-12-24；上游 `rmf_ros2` 代码遵循 Apache-2.0，独立归档不并入自写 MIT 内容。
