# H5：隔离实验环境与证据规范

本专题为攻防机制验证与检测规则评测提供可复核的**隔离实验环境架构、样本安全处置、时间同步与原始证据留存、以及快照回滚残留审计规范**。通过拆解 `clong/DetectionLab`、`redcanaryco/atomic-red-team` 与 `mandiant/flare-fakenet-ng` 的真实配置与源码，明确指出常见实验模板在剪贴板、共享目录、DNS 出口与在线依赖下载上的隐蔽泄露点，确保“静态阅读”“上游报告”与“隔离实测”三类证据严格分层、不混写。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 隔离网络与快照生命周期、样本处置与断网规范、UTC/SHA-256 证据包、三类证据分级与回滚审计 |
| [拆解注释索引](拆解注释/README.md) | 三个逐段中文配置与源码审计入口 |
| [DetectionLab 隔离边界审计](拆解注释/DetectionLab隔离边界审计.md) | `Vagrantfile` 中私有网段、双向剪贴板、宿主机 DNS 解析与共享目录风险行号拆解 |
| [Atomic Red Team 前置与清理拆解](拆解注释/AtomicRedTeam前置与清理拆解.md) | `T1059.001.yaml` 的依赖前置、外网下载隐患与 `cleanup_command` 局限分析 |
| [FakeNet-NG 流量重定向与抓包拆解](拆解注释/FakeNetNG流量重定向与抓包拆解.md) | `default.ini` 与 `windows.py` 的 WinDivert 流量劫持、单/多机模式与 PCAP 落盘 |
| [检测映射](检测映射.md) | 隔离边界破坏告警、实验残留审计清单与证据包校验门禁 |
| [上游原文清单](上游原文/README.md) | 7 个固定提交归档文件、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../../参考资料/来源说明/红队与对抗/隔离实验规范.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [H1：Windows 审计与 Sysmon 事件拆解](../Windows审计与Sysmon/README.md)
- [H2：Sigma 与 YARA 规则拆解](../Sigma与YARA规则拆解/README.md)
- [H3：网络检测与协议日志](../网络检测与协议日志/README.md)
- [H4：遥测覆盖与盲区](../遥测覆盖与盲区/README.md)

## 证据状态

- **静态阅读与配置核验**：本专题归档的 `DetectionLab`、`atomic-red-team` 与 `flare-fakenet-ng` 原文均按固定 Git 提交拉取并完成 SHA-256 校验，行号与配置项均经静态核验。
- **未执行声明**：未在本机启动 Vagrant 虚拟机、未运行 Atomic Red Team 测试命令、未加载 WinDivert 驱动或捕获真实恶意流量。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
