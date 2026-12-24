# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、编译、导入或运行 Slither、solc、Vyper、任何检测器或工具，未执行任何检测步骤。代码块为上游原文行节选（构建脚本从归档原文按行抽取，仅去掉行尾回车符以保持 Markdown 为 LF），未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `crytic/slither`，标签 `0.11.6`，提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`，许可 GNU Affero General Public License v3.0（仓库根 `LICENSE`），取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-编译单元与检测管线注释.md](01-编译单元与检测管线注释.md) | `slither/__main__.py`；`slither/slither.py`；`slither/core/compilation_unit.py`；`slither/core/slither_core.py`；`slither/detectors/abstract_detector.py` | `__main__.py` L65-91、L224-263、L866-900、L994-1020、L1034-1054；`slither.py` L107-152、L199-222、L248-267、L287-302；`compilation_unit.py` L48-88、L306-314、L323-379；`slither_core.py` L383-432、L434-485；`abstract_detector.py` L66-86、L197-242、L243-267 | 命令行单编译单元入口、检测器选择/排除/排序、日志级别与结构化输出流分离、异常与 JSON/SARIF/ZIP 收尾、FailOnLevel 退出码、`Slither` 构造与语言分派、解析与两阶段分析顺序及 `no_fail`、检测器按编译单元注册/注销、`run_detectors`、编译单元容器与计数器、文件作用域缓存、存储布局槽位/偏移计算、忽略评论扫描与区间判定、检测器元数据与 `detect()` 过滤/去重/补丁生成/triage 排序 |
| 02 | [02-Solidity解析与核心对象模型注释.md](02-Solidity解析与核心对象模型注释.md) | `slither/solc_parsing/slither_compilation_unit_solc.py`；`slither/solc_parsing/declarations/contract.py`；`slither/solc_parsing/expressions/expression_parsing.py`；`slither/core/declarations/contract.py`；`slither/core/declarations/function.py`；`slither/core/cfg/node.py` | `slither_compilation_unit_solc.py` L218-266、L455-489、L491-550、L551-582、L584-602、L810-868；`solc_parsing/declarations/contract.py` L204-228、L267-295；`expression_parsing.py` L107-192；`core/declarations/contract.py` L1106-1161、L1163-1176；`core/declarations/function.py` L305-340、L1524-1552、L1554-1562、L1567-1579、L1588-1635、L1646-1681、L1866-1880；`core/cfg/node.py` L433-469、L673-715、L1025-1053、L1080-1111 | 顶层项与 compact/legacy AST 兼容、合约成员分类与延迟解析队列、基础合约与构造调用区分、调用表达式与 `FunctionCallOptions`、import 重命名/remapping 继承解析、线性化祖先与缺失继承、枚举预解析与三阶段内容分析、分析阶段顺序与计时、函数/修饰器/顶层函数的 SlithIR 生成与 SSA 收尾、合约摘要/ERC 签名判定、函数可重入/可发币/访问保护/可重入目标/读写与调用集合、节点 IR 存储/内部调用展开/SSA 读写回写/图连接与可达性 |
| 03 | [03-SlithIR转换SSA与数据依赖注释.md](03-SlithIR转换SSA与数据依赖注释.md) | `slither/visitors/slithir/expression_to_slithir.py`；`slither/slithir/convert.py`；`slither/slithir/utils/ssa.py`；`slither/analyses/data_dependency/data_dependency.py` | `expression_to_slithir.py` L140-169、L172-188、L190-232、L287-322、L324-351、L373-408；`convert.py` L110-152、L477-549、L619-670、L2059-2077；`ssa.py` L110-154、L215-290、L292-327；`data_dependency.py` L55-89、L127-166、L345-374、L389-427、L434-477 | 赋值与复合赋值降级、访问者入口与 RETURN 补 Return、元组赋值/解包、二元运算与有符号移位转换、调用表达式 Argument/InternalCall、内建 caller/origin/selfbalance/callvalue、`convert_expression` 特判与条件/返回补充、临时调用降级/值燃料归并/命名实参重排、左值类型传播与 using-for、启发式固定顺序、入口 Phi 与跨函数状态变量、支配树复制与外部调用后 `PhiCallback`、存储引用指向与支配边界递归、`is_dependent`/`is_tainted`/污点源、编译单元与合约依赖入口、工作队列传递闭包、逐条 IR 依赖与未保护集合 |
| 04 | [04-重入与资金流检测器注释.md](04-重入与资金流检测器注释.md) | `slither/detectors/reentrancy/reentrancy.py`；`slither/detectors/reentrancy/reentrancy_eth.py`；`slither/detectors/reentrancy/reentrancy_no_gas.py`；`slither/detectors/reentrancy/reentrancy_read_before_write.py`；`slither/detectors/functions/arbitrary_send_eth.py` | `reentrancy.py` L47-60、L126-157、L159-218、L261-293、L295-338、L340-360；`reentrancy_eth.py` L18-54、L56-97、L99-143；`reentrancy_no_gas.py` L23-65、L67-103；`reentrancy_read_before_write.py` L18-52、L54-92；`arbitrary_send_eth.py` L40-85、L88-134、L136-156 | `AbstractState` 状态容器、前驱上下文合并与 `skip_father`、节点局部处理与内部调用展平、可回调/可发币/自定义高等级调用钩子、CFG 探索与轻量不动点、遍历入口与函数级去重、`reentrancy-eth` 结果筛选与信息生成、`reentrancy-unlimited-gas` 的 `Send`/`Transfer` 钩子与事件收集、`reentrancy-no-eth` 先读后写筛选、`arbitrary-send-eth` 的 ecrecover/`msg.sender` 索引/`transferFrom`/`msg.value`/不可变目标排除、按声明合约筛选与结果排序 |
| 05 | [05-访问控制升级与代币治理检查注释.md](05-访问控制升级与代币治理检查注释.md) | `slither/detectors/statements/unprotected_upgradeable.py`；`slither/tools/upgradeability/__main__.py`；`slither/tools/upgradeability/checks/initialization.py`；`slither/tools/upgradeability/checks/variables_order.py`；`slither/detectors/functions/external_function.py` | `unprotected_upgradeable.py` L11-30、L33-70、L73-106、L108-142；`upgradeability/__main__.py` L150-192、L238-269、L280-310、L310-368；`checks/initialization.py` L53-82、L119-155、L158-217、L220-263、L266-284；`checks/variables_order.py` L11-65、L68-110；`external_function.py` L140-183、L184-242 | 可销毁入口函数判定、初始化保护与 `onlyProxy`/`onlyDelegateCall` 白名单、`unprotected-upgrade` 元数据与触发条件、upgradeability 检查反射收集与命令行选择、三类检查分派（合约/新旧版本/代理）、main 的 v1/代理/V2 分析顺序、`InitializablePresent`/`InitializableInitializer`/`MissingInitializerModifier`/`MissingCalls`（含 `reinitializer` 豁免与多目标放弃）、状态变量缺失与代理布局差异检查、`external-function` 优化的动态调用/参数写入/继承来源/已调用过滤 |

说明：

- 五篇注释共 90 处代码块节选：17 + 22 + 18 + 16 + 17。每处代码块前的“原文件 `路径` L起-止”标注与节选范围一一对应；“覆盖行范围”列按原文件出现顺序汇总同一篇内的全部范围，个别范围在原文中因讲解顺序或避开含遗留标记的行而分段。
- 部分原文件未纳入代码块但以文字说明引用（例如 `slither/core/declarations/contract.py` 的 ERC 其它判定、`slither/core/declarations/function.py` 的 `all_solidity_variables_used_as_args` 与 SSA 子类实现、`slither/slithir/convert.py` 的 `integrate_value_gas`/`extract_tmp_call`/`remove_unused` 等、`slither/detectors/reentrancy/reentrancy_events.py`、`reentrancy_balance.py`、`slither/tools/upgradeability/checks/constant.py`/`functions_ids.py`/`variable_initialization.py`、`slither/detectors/erc/erc20/arbitrary_send_erc20.py`、其余 `slither/detectors` 与 `slither/analyses` 文件）；它们已归档但未逐段注释，主文与来源说明“已知缺口”列明范围。
- 为使代码块由归档原文逐行抽取且不含上游遗留标记注释，少量节选范围避开或分段：`slither/core/declarations/function.py` 避开 L1563-1566（其中 L1564 含遗留标记注释），拆为 L1554-1562 与 L1567-1579；`slither/tools/upgradeability/checks/initialization.py` 拆为 L220-263 与 L266-284，避开 L264 一带含遗留标记注释的行；`slither/core/slither_core.py`、`slither/core/compilation_unit.py`、`slither/detectors/abstract_detector.py` 的节选范围未触及本文件其它含遗留标记注释的未选行。代码字符未改动，需要完整上下文时请直接查阅原文对应文件。
- 少量节选内容本身含上游文档字符串里的 Markdown 代码围栏字面量（如 `reentrancy_eth.py`、`reentrancy_no_gas.py`、`reentrancy_read_before_write.py`、`arbitrary_send_eth.py`、`unprotected_upgradeable.py`、`initialization.py`、`variables_order.py` 中的示例代码块）；为避免代码块被内层围栏截断，外层围栏使用比内容更长的反引号串，代码字符未改动。
- 注释 01～05 中标注的“未覆盖范围与静态观察”均来自静态源码阅读，未运行验证。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（背景与问题域、版本固定、归档边界）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 2 章（总体架构与执行管线）：对应注释 01 第 1、2 节（命令行入口、检测器选择、日志、异常退出、核心对象构造与阶段顺序、检测器注册/运行）。
- 第 3 章（编译输入与编译单元模型）：对应注释 01 第 3 节（编译单元容器、作用域缓存、存储布局）与注释 02 第 1、2 节（AST 入口、合约/成员解析、继承解析与阶段化分析）。
- 第 4 章（Solidity AST 到核心对象模型）：对应注释 02 第 1 节（`parse_call`、基础合约、成员分类）与第 3 章（合约摘要、ERC 判定）。
- 第 5 章（CFG 构建、节点与函数分析）：对应注释 02 第 3、4 节（函数读写/调用集合与可重入/保护判定、CFG 节点与图操作）。
- 第 6 章（SlithIR 操作、变量与表达式降级）：对应注释 03 第 1 节与注释 02 第 4.2 节（`Node.slithir_generation`）。
- 第 7 章（类型传播、调用解析与 IR 启发式）：对应注释 03 第 2 节。
- 第 8 章（SSA 转换与 Phi 函数）：对应注释 03 第 3 节与注释 02 第 2.5 节（SSA 收尾调用）。
- 第 9 章（数据依赖、污点与未保护函数）：对应注释 03 第 4 节与注释 02 第 3.4 节（`is_protected`）。
- 第 10 章（重入检测族）：对应注释 04 第 1～4 节。
- 第 11 章（任意发送、访问控制与升级保护检测）：对应注释 04 第 5 节与注释 05 第 1 节。
- 第 12 章（升级性检查工具）：对应注释 05 第 2、3、4 节。
- 第 13 章（检测器注册、输出格式与配置抑制）：对应注释 01 第 1、2、4、5 节、注释 04 第 2.3/5.3 节与 [`../检测映射.md`](../检测映射.md)。
- 第 14 章（证据状态、未执行声明与边界）：对应各篇末尾“未覆盖范围与静态观察”、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 90 个内容文件，路径形如 `Slither-0.11.6/slither/slither.py`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身；其自身 10,968 字节、90 行，SHA-256 为 `2ea71f496f05f6692ee874b4acc846065c27db55bbb85781b60df34551c1a922`。
2. 需要与上游仓库比对时，使用固定提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`（标签 `0.11.6`）核对 `crytic/slither`，按文中相对路径与行号定位；`上游原文/Slither-0.11.6/<路径>` 应与该提交同路径文件逐字节一致（本专题归档文件为 Git 工作树原始字节，实际为 CRLF 行尾；代码块展示时由构建脚本去掉行尾回车符，代码字符未变）。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、命令行选项、检测器/检查结果、退出码与检测查询均未在运行环境验证；各篇末尾的“未覆盖范围与静态观察”、主文第 13、14 章、检测映射第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-编译单元与检测管线注释.md](01-编译单元与检测管线注释.md)
- [02-Solidity解析与核心对象模型注释.md](02-Solidity解析与核心对象模型注释.md)
- [03-SlithIR转换SSA与数据依赖注释.md](03-SlithIR转换SSA与数据依赖注释.md)
- [04-重入与资金流检测器注释.md](04-重入与资金流检测器注释.md)
- [05-访问控制升级与代币治理检查注释.md](05-访问控制升级与代币治理检查注释.md)

<!-- kb-navigation:end -->
