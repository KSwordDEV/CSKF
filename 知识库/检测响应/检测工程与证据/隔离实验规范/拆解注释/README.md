# H5 拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的 `DetectionLab` 虚拟机编排文件、`Atomic Red Team` 测试定义与 `FLARE FakeNet-NG` 流量重定向配置/源码进行逐段中文审计与拆解，所有行号均经静态核验。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [DetectionLab 隔离边界审计](DetectionLab隔离边界审计.md) | `DetectionLab/Vagrantfile` | 私有网段划分与默认开启的剪贴板、宿主机 DNS、公网 DNS、共享目录泄露点 |
| [Atomic Red Team 前置与清理拆解](AtomicRedTeam前置与清理拆解.md) | `atomic-red-team/T1059.001.yaml` | `prereq_command`/`get_prereq_command` 外网依赖风险与 `cleanup_command` 覆盖局限 |
| [FakeNet-NG 流量重定向与抓包拆解](FakeNetNG流量重定向与抓包拆解.md) | `flare-fakenet-ng/default.ini`、`windows.py` | `DivertTraffic`、`NetworkMode`、`DumpPackets` 配置与 WinDivert 拦截线程逻辑 |

<!-- kb-navigation:start -->

- [AtomicRedTeam前置与清理拆解.md](AtomicRedTeam前置与清理拆解.md)
- [DetectionLab隔离边界审计.md](DetectionLab隔离边界审计.md)
- [FakeNetNG流量重定向与抓包拆解.md](FakeNetNG流量重定向与抓包拆解.md)

<!-- kb-navigation:end -->
