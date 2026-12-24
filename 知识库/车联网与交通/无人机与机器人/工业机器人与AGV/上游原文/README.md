# 上游原文说明（工业机器人与 AGV 车队调度参考）

本目录为 `R-DEEP-098`（工业机器人与 AGV 检测映射）配套的部分上游原文归档，供核对 [检测映射](../检测映射.md)。本目录聚焦**开源可归档的车队调度侧接口与只读适配器代码**；OPC UA / Mosquitto MQTT / PLC 侧的既有源码级拆解直接链接复用库内 `知识库/网络流量/IoT与OT安全/` 下已归档材料（见 `../检测映射.md` 第 3 节），不在此重复复制。

- **取得时间**：`2026-12-24`。
- **哈希清单**：[SHA256SUMS.txt](SHA256SUMS.txt) 记录除自身外本目录全部文件（含 `README.md`）的 SHA-256。
- **许可原则**：`rmf_ros2` 采用 Apache-2.0，**独立归档，不并入自写 MIT 内容**，保留完整 `LICENSE.md`。

## 1. 来源与许可

| 目录 | 上游 URL | 固定 tag / commit | 许可证与文件 |
| --- | --- | --- | --- |
| `rmf_ros2/` | https://github.com/open-rmf/rmf_ros2 | commit `5c8df593151435739e283d97f5ba0f4db4885133`（默认分支 HEAD，无精确 release tag） | Apache-2.0，[rmf_ros2/LICENSE.md](rmf_ros2/LICENSE.md)（完整 Apache 2.0 许可证文本） |

## 2. 文件清单与原文路径映射

| 本地相对路径 | 上游仓库内路径 | 关键内容与行号 |
| --- | --- | --- |
| [rmf_ros2/LICENSE.md](rmf_ros2/LICENSE.md) | `LICENSE.md` | Apache License Version 2.0 全文 |
| [rmf_ros2/rmf_fleet_adapter/include/rmf_fleet_adapter/StandardNames.hpp](rmf_ros2/rmf_fleet_adapter/include/rmf_fleet_adapter/StandardNames.hpp) | `rmf_fleet_adapter/include/rmf_fleet_adapter/StandardNames.hpp` | 车队调度核心 topic 常量名（均为 `const std::string`）：`FleetStateTopicName = "/fleet_states"`（L26，带前导斜杠）、`destination_requests`（L27）、`robot_mode_requests`（L28）、`robot_path_requests`（L29）、`robot_pause_requests`（L30）、门/电梯请求与状态（L34–42）、竞价/派发 `rmf_task/...`（L55–58）、路网与封道/限速请求（L62–66）、`robot_interrupt_request`（L68）、任务状态/日志（L72–73）、`charging_assignments`（L75）、互斥锁组 topic（L77–80）、`rmf/reservations/request`（L82） |
| [rmf_ros2/rmf_fleet_adapter/include/rmf_fleet_adapter/agv/EasyFullControl.hpp](rmf_ros2/rmf_fleet_adapter/include/rmf_fleet_adapter/agv/EasyFullControl.hpp) | `rmf_fleet_adapter/include/rmf_fleet_adapter/agv/EasyFullControl.hpp` | 车队适配器全控接口头文件：`NavigationRequest`（L83–93，目的地含 `(x, y)`、yaw、map name 与可选 graph index，以及进度更新器 `CommandExecution`）、`StopRequest`（L95–96，`std::function<void(ConstActivityIdentifierPtr)>`，软件任务停止而非硬线急停）、定位请求接口（L98 起）、`RobotCallbacks` 回调组合接口（L355–358） |
| [rmf_ros2/rmf_fleet_adapter/src/rmf_fleet_adapter/agv/EasyFullControl.cpp](rmf_ros2/rmf_fleet_adapter/src/rmf_fleet_adapter/agv/EasyFullControl.cpp) | `rmf_fleet_adapter/src/rmf_fleet_adapter/agv/EasyFullControl.cpp` | `EasyFullControl` 实现：回调注册与运行状态维护、任务执行/更新循环与停止处理（构造入口在 L241–246 区域），用于对照头文件回调声明的实现逻辑 |
| [rmf_ros2/rmf_fleet_adapter/src/read_only/FleetAdapterNode.cpp](rmf_ros2/rmf_fleet_adapter/src/read_only/FleetAdapterNode.cpp) | `rmf_fleet_adapter/src/read_only/FleetAdapterNode.cpp` | 只读/交通调度侧节点初始化：等待 `_mirror`（交通调度镜像）与协商模块后创建 `FleetState` 订阅（L76–84，topic 为 `FleetStateTopicName` 即 `/fleet_states`，QoS `rclcpp::SystemDefaultsQoS().keep_last(10)`，回调 `self->fleet_state_update(...)`）；连接交通调度超时失败分支打印 `Timeout while trying to connect to traffic schedule` 并返回 `nullptr`（L89–92）。注意上游仓库另有 `rmf_fleet_adapter/src/read_only_blockade/FleetAdapterNode.cpp` 同名变体，本归档文件取自 `read_only/` 目录（上游路径与本地路径去掉 `rmf_ros2/` 前缀后逐段一致） |

## 3. 未归档与排除项说明

- **VDA 5050 规范文档未归档（版权与草案状态）**：克隆了 `https://github.com/VDA5050/VDA5050.git` 到临时目录核对，检出 tag `2.0.0`（commit `a8974b1f8bc412f72cca237f14c5578fe1b01224`）。但检出文档（`VDA5050_EN_V1.md` 等）正文明确标注 `Version 2.0.0 RELEASE CANDIDATE, FOR REVIEW!!`（供评审的候选发布稿而非最终版），版权归属德国汽车工业协会 VDA（Copyright VDA）且仓库未提供开源文档许可（无 CC/MIT/Apache 许可授权文本）。因此**未复制任何 VDA5050 文档进本目录**，只在正文中提示其标准地位并标「写卡时核对正式 VDA 5050 发行版文档」。
- **未归档完整 RMF 仓库其余包**：`rmf_ros2` 仓库含 `rmf_fleet_adapter`、`rmf_traffic_ros2`、大量测试与示例 launch 文件，为避免超出「2–6 个真正相关源文件 + LICENSE」的精简归档约定，只选了 `StandardNames.hpp`、`EasyFullControl` 头/源与只读 `FleetAdapterNode.cpp` 4 个源码文件加许可证。
- **PLC / 示教器厂商固件与专有协议文档未归档**：FANUC、KUKA、ABB、Yaskawa 等机械臂控制器私有协议手册受厂商版权与保密条款约束，未抓取也未伪造手册内容；正文涉及具体寄存器/安全位的地方均明确标「写卡时核对目标控制器手册」。
- **排除测试数据与构建产物**：上游测试 `.cpp`、launch 仿真脚本、图片和 CMake 构建缓存均未复制，所有归档文件均远小于 5 MB。

## 4. 使用条件

本目录代码仅用于只读核对 RMF 调度 topic 名、回调接口语义与离线日志分析；不要依据这些源码向运行中的车队注入调度 topic 或调用机器人运动接口。版权归 Open Robotics 及贡献者所有，遵循 Apache-2.0 许可。
