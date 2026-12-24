# Slither 0.11.6 智能合约静态分析机制：编译单元、SlithIR、SSA、数据依赖、检测器与升级检查

本专题以开源智能合约静态分析框架 Slither 的固定版本 **0.11.6** 为样本，拆解“编译输入 → 编译单元与 AST 解析 → 核心对象模型与 CFG → SlithIR 表达降级与启发式 → 类型传播与调用解析 → SSA 与 Phi → 数据依赖与污点 → 重入/任意发送/升级保护检测器 → upgradeability 检查工具 → 输出与配置抑制”的完整机制，并记录各阶段的设计取舍与证据边界。全部内容固定到 `crytic/slither` 标签 `0.11.6`（提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`，许可 GNU Affero General Public License v3.0，仓库根 `LICENSE` 为 AGPL-3.0 全文），代码、随仓库文档、工程元数据与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。未安装、编译、导入或运行 Slither、solc、Vyper、任何检测器或 upgradeability 工具；未执行任何检测步骤。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：背景与问题域、总体架构与执行管线、编译输入与编译单元模型、Solidity AST 到核心对象模型、CFG 构建节点与函数分析、SlithIR 操作变量与表达式降级、类型传播调用解析与 IR 启发式、SSA 转换与 Phi 函数、数据依赖污点与未保护函数、重入检测族、任意发送升级保护与访问面检测、升级性检查工具、检测器注册输出格式与配置抑制、证据状态与边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-编译单元与检测管线注释.md](拆解注释/01-编译单元与检测管线注释.md) | `slither/__main__.py`、`slither/slither.py`、`slither/core/compilation_unit.py`、`slither/core/slither_core.py`、`slither/detectors/abstract_detector.py`：命令行入口与检测器选择/排序、日志与结构化输出流隔离、异常与多格式收尾、`FailOnLevel` 退出码、`Slither` 构造与语言分派、解析/两阶段分析容错、检测器按编译单元注册与运行、编译单元容器与计数器、作用域缓存、存储布局算法、忽略评论扫描与区段判定、检测器元数据与 `detect()` 过滤/去重/补丁/triage（17 处节选） |
| [拆解注释/02-Solidity解析与核心对象模型注释.md](拆解注释/02-Solidity解析与核心对象模型注释.md) | `slither/solc_parsing/slither_compilation_unit_solc.py`、`slither/solc_parsing/declarations/contract.py`、`slither/solc_parsing/expressions/expression_parsing.py`、`slither/core/declarations/contract.py`、`slither/core/declarations/function.py`、`slither/core/cfg/node.py`：顶层项与 AST 代际兼容、基础合约与构造调用、成员分类与延迟解析队列、调用表达式与 `FunctionCallOptions`、import 重命名继承解析、缺失继承与阶段化分析、分析顺序与 IR 收尾、合约摘要与 ERC 签名判定、函数可重入/可发币/访问保护/可重入目标/读写与调用集合、CFG 节点 IR/内部调用展开/SSA 回写/图操作（22 处节选） |
| [拆解注释/03-SlithIR转换SSA与数据依赖注释.md](拆解注释/03-SlithIR转换SSA与数据依赖注释.md) | `slither/visitors/slithir/expression_to_slithir.py`、`slither/slithir/convert.py`、`slither/slithir/utils/ssa.py`、`slither/analyses/data_dependency/data_dependency.py`：赋值/元组/二元/移位/调用/内建函数降级、`convert_expression` 特判与条件/返回补充、临时调用降级与参数重排、类型传播与 using-for、启发式顺序、入口 Phi 与节点 Phi、支配树复制与外部调用后 `PhiCallback`、存储引用指向、依赖查询接口与污点源、编译单元/合约级依赖入口、工作队列传递闭包、逐条 IR 依赖（18 处节选） |
| [拆解注释/04-重入与资金流检测器注释.md](拆解注释/04-重入与资金流检测器注释.md) | `slither/detectors/reentrancy/reentrancy.py`、`reentrancy_eth.py`、`reentrancy_no_gas.py`、`reentrancy_read_before_write.py`、`slither/detectors/functions/arbitrary_send_eth.py`：`AbstractState` 状态容器、前驱合并与 `skip_father`、节点分析内部调用展平、可回调/可发币钩子、CFG 探索与轻量不动点、函数级去重、`reentrancy-eth` 结果筛选与信息生成、`reentrancy-no-eth` 先读后写筛选、`reentrancy-unlimited-gas` 的 `Send`/`Transfer` 钩子、`arbitrary-send-eth` 排除条件与按声明合约筛选（16 处节选） |
| [拆解注释/05-访问控制升级与代币治理检查注释.md](拆解注释/05-访问控制升级与代币治理检查注释.md) | `slither/detectors/statements/unprotected_upgradeable.py`、`slither/tools/upgradeability/__main__.py`、`checks/initialization.py`、`checks/variables_order.py`、`slither/detectors/functions/external_function.py`：可销毁入口函数、初始化保护与白名单修饰器、`unprotected-upgrade` 触发条件、升级工具检查反射收集与命令行选择、三类检查分派、v1/代理/V2 分析流程、`InitializablePresent`/`InitializableInitializer`/`MissingInitializerModifier`/`MissingCalls`、变量缺失与代理布局差异、`external-function` 的排除与继承合并（17 处节选） |
| [检测映射.md](检测映射.md) | Slither 分析链路的观测层次与数据源、关键字段/日志/产物判据、C1～C9 行为链、盲区与证据局限、查询方向与隔离验证设计草稿（未执行）、检测工程使用建议、未验证范围 |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Slither智能合约静态分析.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、AGPL-3.0 许可与 90 个文件的归档边界（根目录 5、`slither/` 顶层 2、`slither/core/` 16、`slither/solc_parsing/` 6、`slither/visitors/` 5、`slither/slithir/` 10、`slither/analyses/` 4、`slither/utils/` 4、`slither/detectors/` 22、`slither/tools/` 8、`docs/` 8），并把握主线：`CryticCompile → SlitherCompilationUnit/解析器 → Contract/Function/CFG Node → SlithIR → apply_ir_heuristics → SSA/Phi → compute_dependency → 检测器 detect()/升级工具 → JSON/SARIF/ZIP 与退出码`。
2. 读第 3 章并对照 [01 注释](拆解注释/01-编译单元与检测管线注释.md)，核对编译单元容器与计数器、`FileScope` 缓存、32 字节槽打包的存储布局算法、`parse_contracts`/`analyze_contracts` 的容错与计时、`_convert_to_slithir` 的收尾顺序、命令行检测器选择与日志流分离、`FailOnLevel` 退出码。
3. 读第 4、5 章并对照 [02 注释](拆解注释/02-Solidity解析与核心对象模型注释.md)，核对 compact/legacy AST 判别、`baseContracts` 与构造调用（`[]` 与 `None` 的差异）、成员分类与三阶段内容分析、`parse_call` 的 gas/value/salt 与命名实参、`is_protected`/`is_reentrant` 的判定边界、节点 IR 与内部调用展开的缓存语义。
4. 读第 6、7、8 章并对照 [03 注释](拆解注释/03-SlithIR转换SSA与数据依赖注释.md)，核对赋值/元组/移位/内建函数降级、`apply_ir_heuristics` 的五步顺序与 Solidity 专属步骤、临时调用降级与实参重排、using-for 类型传播、入口/节点 Phi 条件与外部调用后状态变量索引递增和 `PhiCallback` 放置。
5. 读第 9、10 章并对照 [03 注释](拆解注释/03-SlithIR转换SSA与数据依赖注释.md) 第 4 节与 [04 注释](拆解注释/04-重入与资金流检测器注释.md)，核对 `is_dependent`/`is_tainted` 的上下文归一与 `GENERIC_TAINT`、工作队列传递闭包、`is_protected` 的函数粒度、`AbstractState` 七个字段、`_explore` 的剪枝与 IF 分支处理，以及 `reentrancy-eth`/`reentrancy-no-eth`/`reentrancy-unlimited-gas` 的筛选差异。
6. 读第 11、12、13 章并对照 [04 注释](拆解注释/04-重入与资金流检测器注释.md) 第 5 节与 [05 注释](拆解注释/05-访问控制升级与代币治理检查注释.md)，核对 `arbitrary-send-eth` 的排除清单、`unprotected-upgrade` 的四项触发条件、升级工具的反射收集与三类分派、`initialization` 四个检查的跳过与豁免逻辑、`variables_order` 的两个检查、`external-function` 的排除与继承合并、忽略评论的严格不等式判定与 triage 行为。
7. 读第 14 章与 [检测映射.md](检测映射.md)，把命令行、日志、JSON/SARIF/ZIP 产物、源码忽略注释、构建输入与升级工具 JSON 对应到 C1～C9 行为链；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态来源**：GitHub 仓库 `crytic/slither` 标签 `0.11.6`（提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`）的 90 个选定文件，共 1,283,160 字节、33,300 行（按 LF 分行统计），单文件最大 `slither/slithir/convert.py`（81,549 字节）；分组为根目录 5 个、`slither/` 顶层 2 个、`slither/core/` 16 个、`slither/solc_parsing/` 6 个、`slither/visitors/` 5 个、`slither/slithir/` 10 个、`slither/analyses/` 4 个、`slither/utils/` 4 个、`slither/detectors/` 22 个、`slither/tools/` 8 个、`docs/` 8 个。逐文件 SHA-256 见 `上游原文/SHA256SUMS.txt`（90 行、10,968 字节，自身 SHA-256 为 `2ea71f496f05f6692ee874b4acc846065c27db55bbb85781b60df34551c1a922`）。
- **源码分析**：机制主文（14 章、15 个二级标题含目录）、五篇逐段注释（共 90 处上游原文精确节选：17 + 22 + 18 + 16 + 17，代码字符未改动，仅由构建脚本逐行去掉行尾回车符）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有解析/IR/SSA/依赖/检测器/升级检查行为、误报漏报盲区、观测点与隔离验证步骤属于静态推演，**未执行验证**。
- **本机实测**：无。未安装任何 Python 依赖或编译器，未运行 Slither、solc、Vyper、upgradeability 工具或任何子命令，未编译合约、未生成 AST/IR/SSA/依赖、未运行检测器或检查、未生成或解析 JSON/SARIF/ZIP 产物、未触发 triage 或忽略评论统计，未执行 Sigma/YARA/Suricata 查询。
- **已知缺口**：测试、示例、打印机与仓库其余未选模块（含 `slither/printers/`、其余检测器与 `slither/tools` 子工具、`slither/fixers`、`slither/formatters`、`slither/interfaces`、其余 `slither/core/declarations` 与 `slither/slithir` 文件等）、已归档但未逐段注释的约 2,000 行转换代码与详细解析器（例如 `slither/solc_parsing/declarations/function.py` 的 CFG 构建、`slither/core/slither_core.py` 的 `valid_result`、`slither/utils/output.py` 的序列化）未逐行核对；源码观察到的若干差异（`unregister_detector` 只删首个实例、`is_tainted` 原地扩充 `KEY_INPUT`、节点级 `can_reenter` 与 `can_send_eth` 展开粒度不一致、`_written` 每节点覆盖、`_whitelisted_modifiers` 语义反向、`RETURN` 两处补 `Return` 等）均为静态结论，未复现运行后果；详见 [机制与源码拆解.md](机制与源码拆解.md) 第 14 章与 [来源说明](../../../参考资料/来源说明/红队与对抗/Slither智能合约静态分析.md)。

## 来源与许可摘要

- **上游**：<https://github.com/crytic/slither>，标签 `0.11.6`，提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`，取得日期 2026-12-21。许可 GNU Affero General Public License v3.0（根目录 `LICENSE` 为 AGPL-3.0 全文 661 行，`README.md` 的 License 节声明以 AGPLv3 分发）。归档的 `README.md`、`LICENSE`、`pyproject.toml`、`Makefile`、`CITATION.cff`、源码与文档保持原样，未改动任何字符。
- **归档**：`上游原文/Slither-0.11.6/` 共 90 个文件、1,283,160 字节、33,300 行，单文件最大 `slither/slithir/convert.py`（81,549 字节），全部小于 5 MB；经本地代理稀疏浅克隆（`--depth 1 --branch 0.11.6 --filter=blob:none --sparse`）后从固定提交工作树逐文件原样复制，归档文本为 CRLF 行尾，`SHA256SUMS.txt` 按原始字节计算。
- **仅登记未复制**：仓库其余源码与检测器/工具/打印机、`tests/`/`examples/`/`scripts/`、CI 与工程配置、构建/发布产物、第三方依赖与子模块说明、Sigma/YARA/Suricata 规则与查询；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/Slither智能合约静态分析.md)。
- **许可分层**：本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，其 AGPL-3.0 条款与自写文档许可分别适用，引用或再分发上游原文/派生节选前请阅读 `LICENSE` 全文。
- **更完整的校验记录与引用入口**：见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[上游原文/Slither-0.11.6/LICENSE](上游原文/Slither-0.11.6/LICENSE) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Slither智能合约静态分析.md)。

## 相邻目录

- 上级导航：[安全开发](../../README.md)、[知识库](../../../README.md)
- 相邻专题：[Semgrep 规则匹配与污点分析](../../应用安全工程/Semgrep规则匹配与污点分析/README.md)（同为源码级静态分析框架，可与表达式/规则匹配、污点源汇与数据依赖建模对照）

## 出处

- 上游仓库：<https://github.com/crytic/slither>，标签 `0.11.6`，提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`，取得日期 2026-12-21，许可 AGPL-3.0。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
