# Slither 智能合约静态分析机制：来源说明

本说明登记“Slither 智能合约静态分析”专题（库内位置：[安全开发/智能合约与区块链安全/Slither智能合约静态分析](../../../安全开发/智能合约与区块链安全/Slither智能合约静态分析/README.md)）的来源、取得方式、校验结果、未执行声明与已知缺口。专题全部内容为静态阅读、源码文本分析与 SHA-256 校验；未安装、编译、导入或运行 Slither、solc、Vyper、任何检测器、输出器或 upgradeability 工具，未编译任何智能合约，未生成 AST、IR、SSA、数据依赖或检测/检查产物，未运行任何检测查询或隔离验证。

## 一、已归档来源与选取原则

| 来源 | 固定版本 | 许可 | 库内位置 | 选取范围与原则 |
| --- | --- | --- | --- | --- |
| [crytic/slither](https://github.com/crytic/slither) | 标签 `0.11.6`，提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`（提交信息 `Merge pull request #3062 from crytic/update-slither-0-11-6`，提交日期 2026-07-28），取得日期 2026-12-21 | GNU Affero General Public License v3.0（仓库根 `LICENSE` 为 AGPL-3.0 全文 661 行；`README.md` License 节声明以 AGPLv3 分发） | [上游原文](../../../安全开发/智能合约与区块链安全/Slither智能合约静态分析/上游原文/README.md) | 围绕“命令行入口 → 编译单元与 Solidity AST 解析 → 核心对象/CFG 节点 → SlithIR 降级与启发式 → 类型传播与调用解析 → SSA/Phi → 数据依赖与污点 → 重入/任意发送/升级保护检测器 → upgradeability 检查工具 → 输出与抑制”主线选取 90 个文件：根目录 5 个（`README.md`、`LICENSE`、`pyproject.toml`、`Makefile`、`CITATION.cff`）；`slither/` 顶层 2 个（`__main__.py`、`slither.py`）；`slither/core/` 16 个（编译单元、核心对象、合约/函数声明、CFG 节点、作用域、变量与表达式基类、源映射）；`slither/solc_parsing/` 6 个（Solidity 编译单元解析、合约/函数解析器、表达式解析、变量查找、Yul 解析）；`slither/visitors/` 5 个；`slither/slithir/` 10 个；`slither/analyses/` 4 个；`slither/utils/` 4 个；`slither/detectors/` 22 个；`slither/tools/` 8 个；`docs/` 8 个。 |
| 本库补写的机制文、五篇逐段注释、注释索引、检测映射、上游原文说明与来源说明 | 本项目 | MIT | 专题目录各 Markdown 与本文件 | 共 11 个 Markdown：专题 `README.md`、`机制与源码拆解.md`（14 章）、`检测映射.md`（7 节、C1～C9 行为链）、`拆解注释/README.md`、`拆解注释/01`～`05` 五篇注释（共 90 处原文节选：17 + 22 + 18 + 16 + 17）、`上游原文/README.md`、本来源说明。代码块为上游原文逐行节选（构建脚本从归档文件按行抽取并断言范围与禁用标记；仅逐行去掉行尾回车符以保持 Markdown 为 LF，代码字符未改动）；正文中的行号与行为描述均来自固定提交原文件。 |

选取原则：

- 版本固定到标签 `0.11.6` 的提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`（取得日 2026-12-21 经 `gh api` 查询 `repos/crytic/slither/releases/latest` 与标签列表确认 0.11.x 系列最新稳定发布），不引用其它分支、预发布或未合并提交；`README.md`、`docs/` 下的用法、API、检测器文档与升级文档仅作为文档参照归档。
- 只保留用于机制说明、行号核对与许可遵从的源码/文档/工程元数据；不保存 `tests/`、`examples/`、`scripts/`、CI 配置（`.github/`）、打包与发布脚本、`trophies.md`、打印机（`slither/printers/`）、其余检测器与工具（`slither/tools` 除 `upgradeability` 外的子目录）、`slither/fixers`、`slither/formatters`、`slither/interfaces` 或任何检测规则。
- 单文件均小于 5 MB；最大文件 `Slither-0.11.6/slither/slithir/convert.py`（81,549 字节）；归档共 90 个文件、1,283,160 字节、33,300 行（按 LF 分行统计）。
- 每个上游文件原始字节不改（复制自固定提交工作树，未编辑）；`SHA256SUMS.txt` 按归档原始字节逐项生成并复算。归档工作树文本为 CRLF 行尾（本机 `core.autocrlf=true` 所致），字节哈希与行数统计以原始字节为准（行数按 LF 分行，不把回车符计为分隔）。
- 主题边界为 Slither 自身的静态分析机制；`CryticCompile`、solc/Vyper 编译器与 AST 生成、EVM 语义、被分析合约的业务逻辑、调用方 CI 平台的行为只按源码调用点与随仓库文档描述，未进行系统级或运行时核对。

## 二、仅登记未复制来源

| 来源/材料 | 固定版本/位置 | 未归档原因 | 影响范围 |
| --- | --- | --- | --- |
| `tests/`、`examples/`、`scripts/`、基准与夹具、`trophies.md` | 标签 `0.11.6` 仓库中存在，未归档 | 非分析机制主线；测试/示例数据量大且不是逐行注释对象 | 不核对测试用例覆盖、历史漏洞样例与 CLI 端到端行为；文中不引用测试断言作为结论 |
| 打印机（`slither/printers/`）、其余检测器（未选 statements/functions/operations/variables/erc 文件）、`slither/tools` 除 `upgradeability` 外的子工具、`slither/fixers`、`slither/formatters`、`slither/interfaces`、其余核心声明/表达式/SlithIR/工具模块 | 标签 `0.11.6` 仓库中存在，未归档 | 90 文件清单聚焦核心链路与代表性检测器/工具；其余模块超出本轮归档上限 | 不描述其内部字段、算法、默认值与行号；主文与注释只按文件名/角色提及，并在第 14 章与已知缺口统一列为未覆盖 |
| Xcode/CI/打包与发布配置、`.github/`、锁文件、第三方依赖与子模块说明 | 标签 `0.11.6` 仓库中存在，未归档 | 构建与发布配置不属于静态分析机制；本次只做静态源码阅读，未复现构建 | 不核对依赖版本约束、Python 支持范围、入口点、构建产物与 PyPI 打包差异；具体阈值/行为以实际部署版本为准 |
| 已归档但未逐段注释的文件（`slither/core/slither_core.py` 的 `valid_result`/隐藏结果读写、`slither/core/declarations/contract.py` 的 ERC 其它判定与继承/引用管理、`slither/core/declarations/function.py` 的构造/修饰器/Solidity 子类与 SSA 实现、`slither/solc_parsing/declarations/function.py` 的 CFG 构建与函数体解析、`slither/solc_parsing/declarations/contract.py` 的阶段解析细节、`slither/solc_parsing/yul/parse_yul.py`、`slither/visitors/expression/`、`slither/slithir/convert.py` 的其余约 1,900 行、`slither/slithir/utils/ssa.py` 的 `add_phi_origins`/`update_lvalue`/`copy_ir`、`slither/analyses/write/`、`slither/analyses/evm/`、`slither/utils/output.py`/`command_line.py`、`slither/detectors/abstract_detector.py` 构造校验、其余 20 个检测器文件、`slither/tools/upgradeability/checks/` 的 `abstract_checks.py`/`all_checks.py`/`constant.py`/`functions_ids.py`/`variable_initialization.py`、`variables_order.py` 其余检查类、`initialization.py` 的 `InitializableInherited` 与 `MissingCalls` 方法体开头等） | 标签 `0.11.6` 仓库中存在，已归档 | 逐段注释聚焦主链路关键文件与安全相关段落；受 90 处节选规模约束，部分方法/分支未逐行展开 | 不逐行核对未注释部分的行号与边界；主文或检测映射中仅按调用点/方法名概述，涉及的具体算法（如隐藏结果文件格式、补丁序列化、完整 CFG 构造、Yul 解析、其余检测器与检查算法）列为未覆盖范围 |
| 任何检测规则（Sigma/YARA/Suricata）、检测查询、隔离验证脚本与测试样本、被分析合约与编译产物 | 无（未取得、未固定） | 检测规则与样本不属于本专题固定归档的源码仓库；任务约束下不部署、不执行、不生成规则或样本 | 仅在 [检测映射](../../../安全开发/智能合约与区块链安全/Slither智能合约静态分析/检测映射.md) 第 5 节以“方向草稿”列出查询方向与验证原则，未写成可部署规则，未执行；未生成任何合约、AST、IR 或结果样本 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `crytic/slither` 标签 `0.11.6` 的提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`。取得方式为经本地代理稀疏浅克隆（`--depth 1 --branch 0.11.6 --filter=blob:none --sparse`，稀疏检出 `slither`、`docs`、`examples` 并读取根目录文件），取得日期 2026-12-21；未使用标签压缩包归档，因为需要按路径选取子集并逐文件校验；由归档脚本按预定路径清单从固定提交工作树复制 90 个文件到 `上游原文/Slither-0.11.6/`，复制前后逐字节比对一致。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `Slither-0.11.6/slither/slither.py`），两空格分隔、UTF-8 无 BOM、LF 换行，不含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 本身 90 行、10,968 字节，SHA-256 为 `2ea71f496f05f6692ee874b4acc846065c27db55bbb85781b60df34551c1a922`；首行为 `da331d90de589e430a405b72560d5e0e4716da191d3bf41f243f14d54e7021d6  Slither-0.11.6/CITATION.cff`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。
- 体量：共 90 个内容文件、33,300 行、1,283,160 字节；分组为根目录 5 个/80,572 字节（1,352 行）、`slither/` 顶层 2 个/50,938 字节（1,373 行）、`slither/core/` 16 个/272,435 字节（7,008 行）、`slither/solc_parsing/` 6 个/235,577 字节（5,559 行）、`slither/visitors/` 5 个/79,438 字节（1,904 行）、`slither/slithir/` 10 个/144,900 字节（3,775 行）、`slither/analyses/` 4 个/32,100 字节（853 行）、`slither/utils/` 4 个/54,567 字节（1,482 行）、`slither/detectors/` 22 个/148,843 字节（3,640 行）、`slither/tools/` 8 个/58,410 字节（1,803 行）、`docs/` 8 个/125,380 字节（4,551 行）。逐文件明细见 [上游原文/README.md](../../../安全开发/智能合约与区块链安全/Slither智能合约静态分析/上游原文/README.md)。
- 归档说明：复制文件保留 Git 工作树原始字节；本机检出环境使文本文件行尾为 CRLF，`SHA256SUMS.txt` 按归档原始字节计算；专题 Markdown 中的代码块由构建脚本按行抽取时逐行去掉行尾回车符以保持 LF，代码字符未改动；少数节选含上游文档字符串中的 Markdown 围栏字面量，外层使用更长反引号围栏避免截断。五篇注释的 90 处节选均避开上游含遗留标记的注释行（如 `slither/core/declarations/function.py` L1564、`slither/tools/upgradeability/checks/initialization.py` L264，以及同文件其它未选入范围的遗留标记行）；需要完整上下文时请直接查阅归档原文。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制主文、五篇逐段注释、注释索引、检测映射、上游原文 README、本来源说明）；发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记、机制主文汉字数与二级章节数、检测映射二级章节数与 C1～C9、本地相对链接（含真实存在性）、注释节选数与标题/代码块一致性、SHA-256 逐项复算与上游文件体量，结果记录在提交说明与 `work/` 下的 handoff（该路径被版本库忽略，不在知识库正文中建立链接）。
- 许可提示：根 `LICENSE` 为 AGPL-3.0 全文，AGPL-3.0 对网络交互使用场景下的源码提供义务有专门条款；引用/再分发上游原文或基于其的派生内容（包括注释中展示的代码节选）前，应阅读 `LICENSE` 全文并评估合规义务；本专题不构成法律意见。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、随仓库文档核对与 SHA-256 校验。没有安装、编译、导入或运行 Slither、solc、Vyper、任何检测器、输出器、`upgradeability` 工具或测试；没有编译任何 Solidity/Vyper 合约、没有生成 AST、编译单元、CFG、SlithIR、SSA 或数据依赖；没有运行 `slither` 命令行、没有生成 JSON/SARIF/ZIP 产物、没有执行补丁生成、triage 或忽略评论统计；没有安装任何 Python 依赖、没有访问网络服务或扫描器/平台后端；没有生成、部署或执行任何 Sigma/YARA/Suricata 规则、检测查询或隔离验证步骤；没有构造任何测试合约、攻击样本或配置。检测映射中的观测点、字段判据、C1～C9 行为链、查询方向与隔离验证原则是依据固定源码推理的设计，不是实测结果。

## 五、已知缺口

- **未归档/未逐行核对代码造成的缺口**：`slither/printers/`、其余检测器与 `slither/tools` 子工具、`slither/fixers`、`slither/formatters`、`slither/interfaces`、其余核心声明/表达式/SlithIR 操作类、`slither/solc_parsing` 的其余声明解析器与 Yul 解析细节、`slither/visitors/expression/` 三件、`slither/utils/output.py`/`command_line.py` 的完整实现；已归档但未逐段注释的 `slither/__main__.py` 的 `process_all`/`choose_printers`/`_process` 与输出函数、`slither/core/slither_core.py` 的 `valid_result` 与隐藏结果读写、`slither/core/declarations/contract.py` 的 ERC 其它判定、`slither/core/declarations/function.py` 的构造/修饰器/Solidity 子类与 SSA 实现、`slither/solc_parsing/declarations/function.py` 的 CFG 构建与函数体解析、`slither/solc_parsing/declarations/contract.py` 的各阶段解析细节、`slither/slithir/convert.py` 的其余约 1,900 行、`slither/slithir/utils/ssa.py` 的 `add_phi_origins`/`update_lvalue`/`copy_ir`、`slither/analyses/write/are_variables_written.py`、`slither/analyses/evm/`、`slither/detectors/abstract_detector.py` 的构造校验与 `_is_applicable_detector`、其余 20 个检测器、`slither/tools/upgradeability/checks/` 的 `abstract_checks.py`/`all_checks.py`/`constant.py`/`functions_ids.py`/`variable_initialization.py`、`variables_order.py` 的其余检查类与比较函数、`initialization.py` 的 `InitializableInherited` 与 `MissingCalls` 方法体开头。正文只按已节选调用点、文件结构与文档明确处描述，不推断其内部行号与边界。
- **源码观察与差异（专题保留差异并以源码为准）**：
  - `unregister_detector` 只移除首个匹配实例，而 `register_detector` 按编译单元创建多个实例；`choose_detectors` 在显式列表分支提前返回，跳过影响等级排除/包含与排序；`choose_checks` 在显式列表分支同样提前返回并绕过影响等级排除；`all` 分支的 `IMPACT` 排序行被注释。
  - 节点级 `can_reenter` 只遍历本地 `irs`，而节点级 `can_send_eth` 与函数级两个方法遍历展开后的操作；`all_slithir_operations` 与布尔结果均缓存，后续 IR 修改不会自动失效。
  - `AbstractState._written` 在 `analyze_node` 中每次被当前节点写入集合覆盖；`reentrancy-no-eth` 不检查 `send_eth` 是否包含非当前节点项；`reentrancy-unlimited-gas` 覆写 `can_callback` 后仅识别 `Send`/`Transfer` 且不要求先读后写，并把事件也作为发现项。
  - `is_tainted` 默认将五个 `GENERIC_TAINT` 源原地并入编译单元 `KEY_INPUT` 集合，同一进程内调用顺序会影响后续查询；`is_protected` 以函数粒度决定未保护依赖集合，不追踪局部变量别名，`include_loop=False` 使循环条件中的 `msg.sender` 不计入。
  - `unprotected-upgrade` 仅在“初始化函数写入集合与构造器写入集合的差集非空”时报告；`_whitelisted_modifiers` 命名与返回语义相反（命中 `onlyProxy`/`onlyDelegateCall` 返回 `False` 以排除该函数）；`MissingCalls` 对 `reinitializer` 函数豁免，遇到多个最派生初始化函数时记录错误并放弃。
  - `has_ignore_comment` 的区段判定要求 `start < lines[0]` 且 `end > lines[-1]`（严格不等式）；`next-line` 只检查结果元素最小行号的前一行；triage 分支通过提前返回绕过按 `id` 排序。
  - `convert_expression` 对 `RETURN` 节点追加 `Return` 与 `ExpressionToSlithIR.__init__` 对 `RETURN` 节点的追加构成两处逻辑，是否重复取决于表达式 `get` 结果；`propagate_type_and_convert_call` 中 `NewContract` 不设置 `call_gas`，重复 `.value()` 后者覆盖前者；`propagate_types` 节选止于 `HighLevelCall` 分支开头，其余操作的类型传播未核对。
  - `arbitrary-send-eth` 用返回 `[]` 与 `False` 两种方式表示“无结果”，调用方以真值合并；`Index` 依赖判断用函数/合约上下文，而 `call_value` 依赖判断用节点上下文；`external-function` 在继承来源含动态调用时把相关合约全部函数标记完成并跳过。
  - 已知含遗留标记的行（`slither/core/declarations/function.py` L1564、`slither/tools/upgradeability/checks/initialization.py` L264，以及 `slither/core/slither_core.py` L54、`slither/core/compilation_unit.py` L127、`slither/detectors/abstract_detector.py` L194、`slither/slithir/utils/ssa.py` L344 等未节选行）未复制到专题正文；需要完整上下文时直接查阅归档原文。
- **运行时行为全部未实测**：命令行解析与目标处理、`--no-fail` 与解析异常容错、AST 代际兼容、import 重命名冲突与缺失继承、三阶段解析对象状态、存储布局在各类型与自定义布局下的结果、表达式降级与 IR 转换、类型传播与 using-for、SSA Phi 与 `PhiCallback` 的实际数量、数据依赖闭包与污点查询、重入检测剪枝与结果、`arbitrary-send-eth`/`unprotected-upgrade`/`external-function` 的触发与误报、upgradeability 各检查输出与 JSON、忽略评论边界、补丁生成、triage 交互、`FailOnLevel` 退出码均未在运行环境验证。
- **检测映射未验证**：观测层次、字段判据、C1～C9 行为链、查询方向与隔离验证设计均未执行；未部署任何 Sigma/YARA/Suricata 规则；日志文本、产物字段、退出码与调用方采集能力取决于 Slither 版本、调用包装与平台配置，本专题不作断言。误报/覆盖范围需在隔离环境用合法测试合约评估。
- **元数据与许可细节**：`pyproject.toml` 的依赖、入口点、Python 版本范围未逐项核对；`README.md` 与 `docs/` 中描述的行为只按文档角色参照，不替代源码核对；AGPL-3.0 的具体合规义务由引用/再分发者自行判断，本专题不构成法律意见。
