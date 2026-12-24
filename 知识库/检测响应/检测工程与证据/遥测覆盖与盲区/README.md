# H4：遥测覆盖对比与盲区分析

本专题面向终端检测工程与对抗研究，横向对照**用户态钩子（`ntdll.dll` Inline Hook）、Windows 内核回调、ETW 与 ETW-TI、文件系统微过滤驱动（Minifilter）/ WFP，以及 Linux `auditd` / eBPF** 五类遥测采集层的可见范围、权限要求、抗篡改边界与静默失明特征，并基于 `OSSEM-DM`、`mitre-attack/attack-datasources` 与 `microsoft/krabsetw` 归档源码建立可复核的数据源关系模型与验证方法。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 五层遥测采集架构对照、典型攻击行为覆盖矩阵、静默盲区信号与覆盖验证方法 |
| [拆解注释索引](拆解注释/README.md) | 两个逐段中文模型与 C++ ETW 源码拆解入口 |
| [OSSEM 与 ATT&CK 数据源模型拆解](拆解注释/OSSEM与ATT&CK数据源模型拆解.md) | `OSSEM-DM` 实体关系 YAML 与 `attack-datasources` 进程数据组件拆解 |
| [KrabsETW 用户态订阅实现拆解](拆解注释/KrabsETW用户态订阅实现拆解.md) | `user_trace_001.cpp` 与 `etw.hpp` 的会话注册、消费与控制流拆解 |
| [检测映射](检测映射.md) | 高危行为的跨层兜底策略、遥测失效自监控与 Sigma/Sysmon 联动 |
| [上游原文清单](上游原文/README.md) | 8 个固定提交归档文件、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../../参考资料/来源说明/红队与对抗/遥测覆盖与盲区.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [EDR 对抗与终端监控](../../EDR对抗与终端监控/README.md)
- [H1：Windows 审计与 Sysmon 事件拆解](../Windows审计与Sysmon/README.md)
- [H5：隔离实验环境与证据规范](../隔离实验规范/README.md)

## 证据状态

- **静态阅读与源码核验**：本专题归档的 `OSSEM-DM`、`attack-datasources` 与 `krabsetw` 原文均按固定 Git 提交拉取并完成 SHA-256 校验，行号与符号均经静态核验。
- **未执行声明**：未在本机加载内核驱动、未部署 PPL 保护服务测试 ETW-TI、未运行用户态脱钩或致盲工具。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
