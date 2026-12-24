# CAN fuzz 与 SavvyCAN（R-DEEP-081）

本目录归档 SavvyCAN 模糊测试窗口、JavaScript 脚本引擎与 DBC 加载器机制，以及确定性 CAN 变异实验台代码卡与复现边界。所有动态实验仅限本机 `virtual` 或 Linux `vcan` 隔离环境，禁止在道路车辆或带动力/高压执行回路上 fuzz。

- [案例与复现边界.md](案例与复现边界.md)：SavvyCAN `fuzzingwindow.cpp` 位网格三态/三种扫描模式与非确定性随机源、`scriptcontainer.cpp` 回调与 `sendUDS` 参数顺序、`dbchandler.cpp` DBC 加载解析；`RLEC.js` 弱挑战响应与 ID 改写（仅静态分析）和 `LeafPowertrainBus.dbc` 信号布局边界；观测信号与核对清单（`文档核对`）。
- [代码卡/CAN确定性变异实验台.md](代码卡/CAN确定性变异实验台.md)：基于 `random.Random(seed)` 的确定性经典 CAN 11 位帧生成器 `can_deterministic_fuzz.py`（三态位网格、Sweeping 不受 64 位截断、速率下限 ≥5 ms、仅 `virtual`/`vcanN`，`--selftest` 通过；`文档核对`）。
- [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：SavvyCAN 固定 commit `39045e315d5993e406ddfce0295182cb221c87f9`（MIT）源码、帮助文档与示例归档。

相关阅读：[车载总线与诊断/README.md](../README.md)、[CAN与CANFD/机制与源码拆解.md](../CAN与CANFD/机制与源码拆解.md)。
