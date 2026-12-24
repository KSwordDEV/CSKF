# H2：Sigma 与 YARA 规则拆解

本专题面向检测工程与规则审计，从规范、编译器源码与规则实例三层拆解 **Sigma**（日志无关检测语言）与 **YARA / YARA-X**（二进制与文本模式匹配引擎）的内部机制：涵盖 Sigma 规则规范 v2.1.0、修饰符求值链、`pySigma` 处理管道与关联规则模型，以及 libyara 的 Aho-Corasick 自动机、原子（Atom）启发式质量评分、PE 模块结构化解析与 YARA-X 迁移差异，并结合典型规则做逐段中文注释与误报/性能治理清单。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | Sigma 语法/修饰符/管道/关联模型、YARA 原子提取与 AC 引擎、YARA-X 演进与误报治理 |
| [拆解注释索引](拆解注释/README.md) | 三个逐段中文源码与规则拆解入口 |
| [Sigma 修饰符与管道转换拆解](拆解注释/Sigma修饰符与管道转换拆解.md) | `pySigma` `modifiers.py` 与 `pipeline.py` 核心类与行号注释 |
| [YARA 原子提取与 PE 模块拆解](拆解注释/YARA原子提取与PE模块拆解.md) | `libyara` `atoms.c`、`ahocorasick.c`、`pe.c` 核心函数注释 |
| [库内规则实例逐段注释](拆解注释/库内规则实例逐段注释.md) | 两条 Sigma 规则与一条历史 YARA 规则的字段、条件与调优剖析 |
| [检测映射](检测映射.md) | 规则引擎自身观测点、编译/性能异常指标、误报治理与跨层联动 |
| [上游原文清单](上游原文/README.md) | 19 个固定提交归档文件、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Sigma与YARA规则拆解.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [Sigma 规则库](../../Sigma规则/README.md)
- [YARA 文件规则](../../YARA文件规则/README.md)
- [H1：Windows 审计与 Sysmon 事件拆解](../Windows审计与Sysmon/README.md)
- [H3：网络检测与协议日志](../网络检测与协议日志/README.md)

## 证据状态

- **静态阅读与源码核验**：本专题全部规范、Python/C 源码与规则文本均按固定 Git 提交拉取并校验 SHA-256，行号与符号名称均经静态核验。
- **未执行声明**：未在本机部署 SIEM 后端，未对真实主机日志或恶意样本运行 `pySigma` 转换、`yara`/`yr` 扫描或告警压测。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
