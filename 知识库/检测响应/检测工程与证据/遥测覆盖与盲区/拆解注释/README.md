# H4 拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的 `OSSEM-DM` 实体关系定义、`mitre-attack/attack-datasources` 数据组件定义以及微软 `krabsetw` ETW 订阅封装源码进行逐段中文拆解，所有行号均经静态核验。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [OSSEM 与 ATT&CK 数据源模型拆解](OSSEM与ATT&CK数据源模型拆解.md) | `OSSEM-DM/process_created_process.yml`、`process_created_file.yml`、`attack-datasources/process.yml` | 实体-行为-事件映射关系、Windows 4688 与 Sysmon 对照及 `information`/`activity` 组件划分 |
| [KrabsETW 用户态订阅实现拆解](KrabsETW用户态订阅实现拆解.md) | `krabsetw/user_trace_001.cpp`、`krabsetw/etw.hpp` | `StartTrace`/`OpenTrace`/`EnableTraceEx2`/`ProcessTrace` 生命周期与用户态 ETW 订阅边界 |

<!-- kb-navigation:start -->

- [KrabsETW用户态订阅实现拆解.md](KrabsETW用户态订阅实现拆解.md)
- [OSSEM与ATT&CK数据源模型拆解.md](OSSEM与ATT&CK数据源模型拆解.md)

<!-- kb-navigation:end -->
