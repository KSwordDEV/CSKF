# Semgrep 规则匹配与污点分析

本专题以 Semgrep 开源仓库（标签 `v1.190.0`，提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`）为样本，拆解其静态分析核心机制：规则模型与公式解析（`Xpattern`、`Rule.formula`、`Parse_rule*`）、模式匹配与元变量（匹配单子、`Pattern_vs_code` 等价分支、`metavariable-pattern`/`metavariable-regex`、条件过滤、ReDoS 检查）、常量传播与 svalue 数据流（`Constant_propagation`、`Dataflow_svalue`、`Dataflow_core`、`Dataflow_var_env`、部分求值与整数语义）、AST 到 IL 与 CFG 构建、污点规格与 OSS 污点数据流（标签前置条件、`requires`、传播器、auto-cleaning、lval 环境、lambda 跟踪与资源上限）、规则预过滤（`Analyze_rule`、`Regexp_prefilter`）以及扫描执行与结果语义（核心配置、目标忽略、匹配上限、nosemgrep 抑制、JSON 输出、pysemgrep 核心调用与退出码决策）。重点不在“如何编写规则”或“如何部署 Semgrep”，而在“一条规则从 YAML/远程配置进入核心后，经过哪些数据结构与算法产生命中、轨迹、抑制与退出码，哪些环节存在精度边界和观测面”。

内容全部来自公开仓库固定提交的源码、Schema 与元数据的静态阅读和文本分析。没有安装、编译、启动或执行 Semgrep、osemgrep、pysemgrep、semgrep-core、OCaml/opam/Python 依赖、任何规则引擎或测试/基准脚本；没有运行任何规则匹配、常量传播、数据流、污点分析、扫描、nosemgrep、autofix、查询或 Sigma/YARA/Suricata 规则。核对的是上游文件字节与 SHA-256，不是运行结果。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：定位与固定版本、仓库结构与模块分工、规则模型与解析、模式匹配与元变量、语义等价与条件求值、预过滤与 `-fast`、常量传播与 svalue 数据流、AST→IL/CFG 与限制、污点规格与标签条件、OSS 污点数据流、匹配引擎调度与超时、核心扫描/目标忽略/结果、错误/退出码/nosemgrep、输出与检测映射、静态观察差异与未执行声明 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-规则加载与配置解析注释.md](拆解注释/01-规则加载与配置解析注释.md) | 产品与规则来源、Xpattern/Rule 模型、公式种类、`parse_rule`/`parse_taint_*`、版本兼容、Schema 与 Python `config_resolver`/`rule.py`（28 处节选） |
| [拆解注释/02-模式匹配与元变量注释.md](拆解注释/02-模式匹配与元变量注释.md) | 匹配环境与单子、元变量绑定与 `...`/`$...ARGS`、`Pattern_vs_code` 分支、公式求值、`filter_ranges` 条件、`metavariable-pattern`/`metavariable-regex`、`Eval_generic`、范围运算与 ReDoS（28 处节选） |
| [拆解注释/03-常量传播与数据流注释.md](拆解注释/03-常量传播与数据流注释.md) | 基本常量传播、svalue fixpoint 与 transfer、变量环境、部分求值与整数溢出/除法、AST→IL 环境与 Fixme 降级、CFG 构建、IL 左值/指令/语句、CFG 可达性与限制常量（28 处节选） |
| [拆解注释/04-污点分析与调用追踪注释.md](拆解注释/04-污点分析与调用追踪注释.md) | 污点规格模型与解析、调用轨迹与污点项、标签前置条件求解与报告条件、传播器/汇的传播点、OSS 污点匹配 `matches_of_effect`、规则组扫描、transfer 与 auto-clean、Best matches fixpoint、lval 上限与延迟传播、输入环境、lambda 环境、污点限制（28 处节选） |
| [拆解注释/05-扫描执行与结果抑制注释.md](拆解注释/05-扫描执行与结果抑制注释.md) | `Scan_CLI` 配置与默认值、核心扫描配置与 10,000 匹配上限、`scan_exn`/`match_rules`/两级后处理、`semgrepignore` 与默认忽略清单、`is_minified`、污点预过滤、错误严重级别、`Core_result`、nosemgrep 抑制、JSON 输出、pysemgrep 核心参数与超时统计、退出码常量与 `output`/`wrapper`/CI 退出决策（26 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心与 CLI 日志/结果/文件/网络证据、C1～C9 行为链、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v1.190.0`、提交与许可、选取与排除范围、分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `Semgrep-v1.190.0/src/rule/Rule.ml`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，建立共同前提：上游固定为 `v1.190.0`（`59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`），根许可 LGPL-2.1；开源 OSS 核心面向单文件分析，跨文件/跨函数与 Pro 引擎能力位于 AppSec Platform 一侧；规则先被解析成 `Rule.t`（search/taint/extract/steps/join/SCA 模式），公式由叶子模式 `P` 与 `And`/`Or`/`Not`/`Inside`/`Anywhere` 组成，解释与 `where` 条件挂在 `formula.conditions`。
2. 读第 4～6 章，对照 [02 注释](拆解注释/02-模式匹配与元变量注释.md)：模式匹配以 `Match_patterns` 收集叶子候选，`Pattern_vs_code` 分支顺序决定等价规则（别名、析取、强转、点访问、导入等价、元变量、省略号、常量传播等），`Match_search_mode` 按模式 id 分组求值公式并做交集/差集与 `filter_ranges` 条件筛选；预过滤在文件级与规则级剪枝，解析失败或范围式污点规则会退化/取消约束。
3. 读第 7～8 章与 [03 注释](拆解注释/03-常量传播与数据流注释.md)：基本常量传播按“只赋值一次”和 `final` 标记写入常量环境；数据流侧把函数与顶层语句翻译为 IL/CFG 后迭代 svalue 前向 fixpoint，超时（0.15 秒）返回未收敛映射继续回填；赋值、方法调用、未知副作用与整数溢出/除法都有保守退化分支。
4. 读第 9～11 章与 [04 注释](拆解注释/04-污点分析与调用追踪注释.md)：污点规则由源/净化器/传播器/汇四类规格组成，汇无 `requires` 时默认要求 `__SOURCE__` 标签；公式匹配先算出源/汇/传播点与谓词，再由 `OSS_dataflow_tainting` 以 lval 环境做 0.2 秒前向 fixpoint，支持字段敏感、传播器延迟配对与自动净化，受变量/字段/污点集/偏移上限约束；`OSS_match_tainting_mode` 按 `sink` 或 `source` 选项组织发现与调用轨迹。
5. 读第 12～14 章与 [05 注释](拆解注释/05-扫描执行与结果抑制注释.md)：核心扫描默认开启规则预过滤，单文件匹配超过 10,000 时整文件匹配被清空并报 `TooManyMatches`；目标发现受内置 `semgrepignore` 与 `is_minified`/`is_big` 影响；nosemgrep 在核心后处理阶段标记 `is_ignored`，JSON 中保留标记；`error_on_findings`、`--strict`、`--suppress-errors`、CI 审计模式与平台覆盖按不同顺序决定退出码。
6. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态推理/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证未执行。
7. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `semgrep/semgrep` 标签 `v1.190.0`（提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`）的 90 个选定文件（根目录与许可 6、规则 Schema 与选项 3、规则模型与解析 13、模式匹配/常量传播/数据流/IL 16、匹配引擎与污点分析 21、核心扫描/目标发现/忽略/预过滤 12、结果报告与 nosemgrep 抑制 3、osemgrep 与 pysemgrep CLI 16），共 1,962,005 字节、51,321 行，单文件最大 `src/matching/Pattern_vs_code.ml`（158,452 字节），逐文件 SHA-256 见 `上游原文/SHA256SUMS.txt`（清单自身 SHA-256 为 `62b5d8461946fa19e639ba3646441cd43df6cb80d115315b1d1ba21ee0780fda`）。行号均相对 `上游原文/Semgrep-v1.190.0/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节）、五篇逐段注释（共 138 处上游原文精确节选，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有匹配语义、数据流收敛/超时、污点传播、误报/漏报盲区、检测观测点与隔离验证步骤属于静态推演，**未执行验证**。
- 本机实测：无。未安装任何 OCaml/opam/Python 依赖，未构建或运行 semgrep-core、osemgrep、pysemgrep 或任何子命令，未执行模式匹配、常量传播、数据流、污点分析、nosemgrep、autofix、规则校验、扫描、测试或隔离验证，未访问 Semgrep Registry/AppSec Platform/fail-open 端点或执行 Sigma/YARA/Suricata 查询。
- 已知缺口：测试/夹具/基准与仓库其余未选模块（含 Pro/跨文件数据流、`Rule_fetching.ml`、`Cli_json_output.ml`、`Core_runner.ml`、`Text_output.ml`、`Autofix.ml`、`Analyze_pattern.ml`、`Dataflow_tainting.ml` 等）、`semgrep_interfaces/` 子目录自有 `LICENSE`/`NOTICE` 与其余接口文件、生成数据、第三方依赖与 Registry 规则未归档或未逐文件核对；源码与文档/注释差异（如 README 将跨文件能力归于 Pro、OCaml 规则哈希只取 id 而 Python 对去 metadata 的规则 JSON 做 SHA-256、ATD 与 Python 选项默认值分别维护）、静态边界（svalue/taint 超时后继续使用中间结果、污点上限静默丢弃、auto-cleaning、默认忽略测试/依赖目录、10,000 匹配整文件降级、nosemgrep 后缀匹配与多 id 行为、`--suppress-errors` fail-open 改写退出码、CI 依赖解析失败优先退出 2 等）均为静态阅读结论，未复现运行后果；详见[机制与源码拆解.md](机制与源码拆解.md) 第 15 章、[拆解注释/05-扫描执行与结果抑制注释.md](拆解注释/05-扫描执行与结果抑制注释.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)。

## 来源与许可摘要

- 上游：<https://github.com/semgrep/semgrep>，标签 `v1.190.0`，提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`，取得日期 2026-12-21。许可 GNU LGPL v2.1（根目录 `LICENSE`，`COPYRIGHT` 声明 `Copyright (C) 2019, 2020, 2021, 2022, 2023, 2024 Semgrep Inc.`）；所选 `cli/src/semgrep/semgrep_interfaces/rule_schema_v2.atd` 所在子目录另有自己的 `LICENSE` 与 `NOTICE`（同为 LGPL v2.1，版权行 `Copyright (C) Semgrep, Inc.`），两份文件因 90 文件归档上限未复制，差异已在[来源说明](../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)登记。归档的 `README.md`、`SECURITY.md`、`semgrep.opam`、`.semgrepignore`、Schema/ATD 与源码文件保持原样，未改动任何字符。
- 归档：`上游原文/Semgrep-v1.190.0/` 共 90 个文件、1,962,005 字节、51,321 行，单文件最大 `src/matching/Pattern_vs_code.ml`（158,452 字节），全部小于 5 MB。选取根目录 6、Schema 3、规则模型与解析 13、匹配/常量传播/数据流/IL 16、引擎与污点 21、核心扫描/目标/预过滤 12、报告 3、CLI 16；全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区 CRLF 副本，未检出 Git 历史。
- 仅登记未复制：仓库其余源码与 Pro/跨文件模块、`tests/`/`testdata/`/`fixtures/`/`benchmarks/`、生成物与二进制、`semgrep_interfaces/` 的 `LICENSE`/`NOTICE` 与其余接口定义、Registry 规则包与 AppSec Platform/fail-open 后端、第三方依赖、Sigma/YARA/Suricata 规则与查询；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 LGPL-2.1 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)。

## 相邻目录

- 上级导航：[应用安全工程](../README.md)
- 相邻专题：[OWASP安全速查手册](../OWASP安全速查手册/README.md)（应用安全基线与控制项，可与 Semgrep 规则检查的开发期检测对照）
- 相邻专题：[Presidio敏感信息识别与匿名化](../数据安全与隐私/Presidio敏感信息识别与匿名化/README.md)（数据流与敏感信息识别，可与污点源/汇建模对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
