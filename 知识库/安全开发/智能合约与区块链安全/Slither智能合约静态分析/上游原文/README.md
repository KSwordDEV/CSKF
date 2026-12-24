# 上游原文：crytic/slither 0.11.6

本目录保存本专题引用的 Slither 上游原文、随仓库文档、工程元数据与许可文件，供静态复核使用。全部文件取自 `crytic/slither` 标签 `0.11.6`（提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`），许可 GNU Affero General Public License v3.0（仓库根 `LICENSE` 为 AGPL-3.0 全文，`README.md` 的 License 节声明 “Slither is licensed and distributed under the AGPLv3 license.”），取得日期 2026-12-21。未安装、编译、导入或运行 Slither、solc、Vyper 或任何检测器/工具；本目录仅作原文归档与校验。

## 固定版本与取得方式

- 仓库：<https://github.com/crytic/slither>，标签 `0.11.6`，提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`（提交信息 `Merge pull request #3062 from crytic/update-slither-0-11-6`，提交日期 2026-07-28），取得日期 2026-12-21。该标签指向该提交。
- 取得方式：经本地代理稀疏浅克隆（`--depth 1 --branch 0.11.6 --filter=blob:none --sparse`，稀疏检出 `slither`、`docs`、`examples` 并读取根目录文件），从工作树逐文件原样复制，未修改原始字节，未使用标签或源码压缩包；未检出历史与其它分支。归档脚本按预先确定的路径清单复制 90 个文件并计算 SHA-256。
- 行尾说明：归档文件保留 Git 工作树原始字节；本机检出环境 `core.autocrlf=true` 使文本文件行尾为 CRLF。专题 Markdown 中展示的代码块在抽取时逐行去掉行尾回车符以保持 LF，代码字符未改动；`SHA256SUMS.txt` 按归档文件原始字节计算。

## 许可提示

- 根目录 `LICENSE` 为 GNU Affero General Public License v3.0 全文（661 行，含标题、前言、条款与附录；L1 起为 `GNU AFFERO GENERAL PUBLIC LICENSE`，L619 为 `END OF TERMS AND CONDITIONS`，其后为附加条款适用说明）。
- `README.md` 的 License 节写明 Slither 以 AGPLv3 许可分发，商业场景如需例外条款可联系版权方；`pyproject.toml` 中的许可字段与分类器也指向 AGPL 许可。
- AGPL-3.0 对网络交互场景下的源码提供义务有专门条款；引用或再分发本目录文件或注释中的派生内容（含逐行节选）前，应先阅读 `LICENSE` 全文并履行相应义务。本专题不提供法律意见。

## 选取与排除范围

- 选取（共 90 个文件）：根目录 5 个（`README.md`、`LICENSE`、`pyproject.toml`、`Makefile`、`CITATION.cff`）；`slither/` 顶层 2 个（`__main__.py`、`slither.py`）；`slither/core/` 16 个（编译单元与核心对象、`Contract`/`Function` 声明、CFG 节点、作用域、变量与表达式基类、源映射）；`slither/solc_parsing/` 6 个（Solidity 编译单元解析、合约/函数解析器、表达式解析、变量查找、Yul 解析）；`slither/visitors/` 5 个（表达式访问者基类、常量折叠、读写变量收集、表达式转 SlithIR）；`slither/slithir/` 10 个（IR 转换与启发式、SSA 工具、操作基类与赋值/二元/内部调用/高级调用/低级调用/发送操作、引用变量）；`slither/analyses/` 4 个（数据依赖、变量写入分析、EVM 转换与 CFG 构建）；`slither/utils/` 4 个（算术、表达式操纵、输出、命令行）；`slither/detectors/` 22 个（检测器基类与注册表、重入族与任意发送 ETH、未保护升级、委托调用/弃用调用/严格相等、外部函数、自杀、低级调用与返回值检查、未初始化状态变量、预声明使用、ERC20 相关检测）；`slither/tools/` 8 个（upgradeability 入口、检查基类与注册表、初始化/变量顺序/常量/函数 ID/变量初始化检查）；`docs/` 8 个（文档索引、用法、SlithIR/JSON 输出/静态分析 API、检测器文档与新增指南、升级性检查文档）。
- 排除（未归档）：`tests/` 与测试夹具、`examples/` 示例合约、`scripts/` 与 CI 配置（`.github/`）、本地化/资源文件、Docker 与打包配置、`trophies.md` 等历史统计列表、其余未选取的检测器（如 ERC20 其余检测、其它 statements/functions/operations/variables 检测器）、打印机（`slither/printers/`）与其余工具（如 `slither/tools` 下除 upgradeability 外的子工具）、`slither/analyses` 下其余分析模块、`slither/fixers`、`slither/formatters`、`slither/interfaces`、`slither/utils` 的其余文件、`slither/solc_parsing` 的其余解析器与模型文件、`slither/slithir` 的其余操作/变量/工具文件等。
- 归档存在少量“被引用但未纳入”的模块与类（例如 `slither/printers/`、`slither/tools` 的其它子工具、`slither/fixers`、`slither/solc_parsing` 的其余声明解析器、`slither/slithir/operations` 的其余操作类、`slither/core/declarations` 的其余声明类等）；它们不在 90 个文件清单内，主文第 14 章与来源说明统一列为缺口。
- 单个文件均小于 5 MB；最大文件为 `Slither-0.11.6/slither/slithir/convert.py`（81,549 字节）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| `根目录` | 5 | 80,572 | 1,352 |
| `slither/`（顶层） | 2 | 50,938 | 1,373 |
| `slither/core/` | 16 | 272,435 | 7,008 |
| `slither/solc_parsing/` | 6 | 235,577 | 5,559 |
| `slither/visitors/` | 5 | 79,438 | 1,904 |
| `slither/slithir/` | 10 | 144,900 | 3,775 |
| `slither/analyses/` | 4 | 32,100 | 853 |
| `slither/utils/` | 4 | 54,567 | 1,482 |
| `slither/detectors/` | 22 | 148,843 | 3,640 |
| `slither/tools/` | 8 | 58,410 | 1,803 |
| `docs/` | 8 | 125,380 | 4,551 |
| 合计 | 90 | 1,283,160 | 33,300 |

## 校验文件

- [SHA256SUMS.txt](SHA256SUMS.txt)：90 行，10,968 字节，SHA-256 为 `2ea71f496f05f6692ee874b4acc846065c27db55bbb85781b60df34551c1a922`。路径相对本目录（形如 `Slither-0.11.6/slither/slither.py`），两空格分隔，UTF-8 无 BOM、LF，不含 `README.md` 与自身。
- 首行示例：`da331d90de589e430a405b72560d5e0e4716da191d3bf41f243f14d54e7021d6  Slither-0.11.6/CITATION.cff`。
- 复验：在本目录（`上游原文/`）执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取每行 `hash  path` 并计算 `hashlib.sha256(open(path,'rb').read()).hexdigest()` 比对。生成后已逐项复算，90/90 一致，0 个不匹配。

## 文件清单

| 序号 | 路径（相对 `上游原文/`） | 字节 | 行数 | SHA-256（前 16 位） |
| ---: | --- | ---: | ---: | --- |
| 1 | `Slither-0.11.6/README.md` | 35,089 | 365 | `49f99ebcbb7e62c9` |
| 2 | `Slither-0.11.6/LICENSE` | 35,184 | 661 | `e0eedba615d5cd1b` |
| 3 | `Slither-0.11.6/pyproject.toml` | 6,534 | 185 | `717d1cc54e5831a1` |
| 4 | `Slither-0.11.6/Makefile` | 1,949 | 77 | `4c1df2a83137c47a` |
| 5 | `Slither-0.11.6/CITATION.cff` | 1,816 | 64 | `da331d90de589e43` |
| 6 | `Slither-0.11.6/docs/src/SUMMARY.md` | 1,397 | 33 | `a146c156c89120bd` |
| 7 | `Slither-0.11.6/docs/src/Usage.md` | 5,032 | 161 | `655398b925083961` |
| 8 | `Slither-0.11.6/docs/src/api/SlithIR.md` | 9,057 | 201 | `9f9a6f6c49ef33b2` |
| 9 | `Slither-0.11.6/docs/src/api/JSON-output.md` | 8,079 | 182 | `a3a887a993c6202c` |
| 10 | `Slither-0.11.6/docs/src/api/static_analysis.md` | 8,899 | 124 | `fa699e644296cf23` |
| 11 | `Slither-0.11.6/docs/src/detectors/Detector-Documentation.md` | 76,343 | 3,230 | `22a46cd3cdb54ecc` |
| 12 | `Slither-0.11.6/docs/src/detectors/Adding-a-new-detector.md` | 2,672 | 68 | `5e3b33ad874fa039` |
| 13 | `Slither-0.11.6/docs/src/tools/Upgradeability-Checks.md` | 13,901 | 552 | `6bf5c1a51c8915d2` |
| 14 | `Slither-0.11.6/slither/__main__.py` | 37,407 | 1,060 | `394f6ac0806be29d` |
| 15 | `Slither-0.11.6/slither/slither.py` | 13,531 | 313 | `c118a7b75b2d22df` |
| 16 | `Slither-0.11.6/slither/core/compilation_unit.py` | 15,445 | 385 | `4ea793892e1420ab` |
| 17 | `Slither-0.11.6/slither/core/slither_core.py` | 30,222 | 702 | `43891cc7f984491b` |
| 18 | `Slither-0.11.6/slither/core/declarations/contract.py` | 64,561 | 1,624 | `284c638b232e0a24` |
| 19 | `Slither-0.11.6/slither/core/declarations/function.py` | 75,201 | 1,891 | `e02e148f3515d43d` |
| 20 | `Slither-0.11.6/slither/core/cfg/node.py` | 42,263 | 1,114 | `b563720b4dea0897` |
| 21 | `Slither-0.11.6/slither/core/scope/scope.py` | 8,693 | 231 | `a0fc6c2d0d1e2488` |
| 22 | `Slither-0.11.6/slither/core/variables/variable.py` | 5,836 | 186 | `826e3184f7538415` |
| 23 | `Slither-0.11.6/slither/core/variables/state_variable.py` | 3,364 | 94 | `43bc974ac8a42995` |
| 24 | `Slither-0.11.6/slither/core/variables/local_variable.py` | 2,304 | 76 | `7da6f10f931a46d2` |
| 25 | `Slither-0.11.6/slither/core/expressions/expression.py` | 354 | 14 | `181d421a87450507` |
| 26 | `Slither-0.11.6/slither/core/expressions/binary_operation.py` | 6,124 | 178 | `d8d9f7fbfa3e50ac` |
| 27 | `Slither-0.11.6/slither/core/expressions/call_expression.py` | 3,284 | 100 | `5cb530a60df6e587` |
| 28 | `Slither-0.11.6/slither/core/expressions/assignment_operation.py` | 4,282 | 117 | `4603e295b9269742` |
| 29 | `Slither-0.11.6/slither/core/expressions/member_access.py` | 901 | 29 | `51dfb06505dd9ce3` |
| 30 | `Slither-0.11.6/slither/core/expressions/index_access.py` | 912 | 30 | `fd4dba98b0deb3bd` |
| 31 | `Slither-0.11.6/slither/core/source_mapping/source_mapping.py` | 8,689 | 237 | `ec629ea7c9523cea` |
| 32 | `Slither-0.11.6/slither/solc_parsing/slither_compilation_unit_solc.py` | 40,321 | 870 | `80d0a922f2a1ee3f` |
| 33 | `Slither-0.11.6/slither/solc_parsing/declarations/contract.py` | 38,910 | 877 | `4fa0637b3beeb2cc` |
| 34 | `Slither-0.11.6/slither/solc_parsing/declarations/function.py` | 75,817 | 1,696 | `e0a29b9a61bbfc5e` |
| 35 | `Slither-0.11.6/slither/solc_parsing/expressions/expression_parsing.py` | 28,486 | 674 | `143f3aa1fdaa981a` |
| 36 | `Slither-0.11.6/slither/solc_parsing/expressions/find_variable.py` | 20,155 | 514 | `df67d2f52528b6a5` |
| 37 | `Slither-0.11.6/slither/solc_parsing/yul/parse_yul.py` | 31,888 | 928 | `92f107b8f77f17a3` |
| 38 | `Slither-0.11.6/slither/visitors/slithir/expression_to_slithir.py` | 34,656 | 796 | `7cc692b9691b69d1` |
| 39 | `Slither-0.11.6/slither/visitors/expression/expression.py` | 12,520 | 348 | `053fb4c3ab7a0900` |
| 40 | `Slither-0.11.6/slither/visitors/expression/constants_folding.py` | 20,490 | 466 | `2668d758c38010dd` |
| 41 | `Slither-0.11.6/slither/visitors/expression/write_var.py` | 6,049 | 154 | `3c3df54e25454d1f` |
| 42 | `Slither-0.11.6/slither/visitors/expression/read_var.py` | 5,723 | 140 | `e1339758f63b6db4` |
| 43 | `Slither-0.11.6/slither/slithir/convert.py` | 81,549 | 2,077 | `edda33698c0f8f39` |
| 44 | `Slither-0.11.6/slither/slithir/utils/ssa.py` | 35,372 | 857 | `48386c66a119f722` |
| 45 | `Slither-0.11.6/slither/slithir/operations/operation.py` | 1,712 | 66 | `3d47fa5e1eec7bd2` |
| 46 | `Slither-0.11.6/slither/slithir/operations/assignment.py` | 2,335 | 62 | `06bc5551171bbc44` |
| 47 | `Slither-0.11.6/slither/slithir/operations/binary.py` | 5,274 | 158 | `e770ee4b1df7005f` |
| 48 | `Slither-0.11.6/slither/slithir/operations/internal_call.py` | 3,475 | 96 | `4888d0d28b43db2c` |
| 49 | `Slither-0.11.6/slither/slithir/operations/high_level_call.py` | 7,226 | 201 | `ad64d37f25ff5f27` |
| 50 | `Slither-0.11.6/slither/slithir/operations/low_level_call.py` | 4,114 | 134 | `228e917a30e05cb3` |
| 51 | `Slither-0.11.6/slither/slithir/operations/send.py` | 1,676 | 48 | `b844d2464579e10d` |
| 52 | `Slither-0.11.6/slither/slithir/variables/reference.py` | 2,167 | 76 | `fb027d82fb358302` |
| 53 | `Slither-0.11.6/slither/analyses/data_dependency/data_dependency.py` | 19,466 | 521 | `5f1f004658b83681` |
| 54 | `Slither-0.11.6/slither/analyses/write/are_variables_written.py` | 4,139 | 114 | `3ff881dcc9c12d5f` |
| 55 | `Slither-0.11.6/slither/analyses/evm/convert.py` | 7,880 | 199 | `c53996d1930931b5` |
| 56 | `Slither-0.11.6/slither/analyses/evm/evm_cfg_builder.py` | 615 | 19 | `d97d9b1a3b04fd29` |
| 57 | `Slither-0.11.6/slither/utils/arithmetic.py` | 2,419 | 84 | `11a45653ac87640f` |
| 58 | `Slither-0.11.6/slither/utils/expression_manipulations.py` | 9,078 | 227 | `d23a146334691eeb` |
| 59 | `Slither-0.11.6/slither/utils/output.py` | 29,096 | 756 | `edb577a3baae0838` |
| 60 | `Slither-0.11.6/slither/utils/command_line.py` | 13,974 | 415 | `7124c14832264449` |
| 61 | `Slither-0.11.6/slither/detectors/abstract_detector.py` | 11,517 | 305 | `035d4c019e3ab5ab` |
| 62 | `Slither-0.11.6/slither/detectors/all_detectors.py` | 6,823 | 109 | `891ae8af25d28ede` |
| 63 | `Slither-0.11.6/slither/detectors/reentrancy/reentrancy.py` | 13,821 | 361 | `f43845a39ebe1e83` |
| 64 | `Slither-0.11.6/slither/detectors/reentrancy/reentrancy_eth.py` | 8,628 | 193 | `e3ee1ae33152b675` |
| 65 | `Slither-0.11.6/slither/detectors/reentrancy/reentrancy_no_gas.py` | 9,293 | 217 | `b05a29df6ff74726` |
| 66 | `Slither-0.11.6/slither/detectors/reentrancy/reentrancy_read_before_write.py` | 7,114 | 170 | `371f0268dc1c755c` |
| 67 | `Slither-0.11.6/slither/detectors/reentrancy/reentrancy_events.py` | 7,299 | 179 | `20ad23a8a83b5f43` |
| 68 | `Slither-0.11.6/slither/detectors/reentrancy/reentrancy_balance.py` | 8,862 | 202 | `90ab9385dde78ef5` |
| 69 | `Slither-0.11.6/slither/detectors/reentrancy/token.py` | 3,700 | 98 | `9d5bdaa86fc3a2e7` |
| 70 | `Slither-0.11.6/slither/detectors/statements/unprotected_upgradeable.py` | 5,648 | 143 | `e736b68879d51f1f` |
| 71 | `Slither-0.11.6/slither/detectors/statements/controlled_delegatecall.py` | 2,622 | 70 | `e360ad90ab2ca70e` |
| 72 | `Slither-0.11.6/slither/detectors/statements/deprecated_calls.py` | 7,800 | 198 | `db4a817a3ed1d430` |
| 73 | `Slither-0.11.6/slither/detectors/statements/incorrect_strict_equality.py` | 7,636 | 198 | `b74a385081f62d34` |
| 74 | `Slither-0.11.6/slither/detectors/functions/external_function.py` | 12,604 | 263 | `5b5cce1fcbbb462b` |
| 75 | `Slither-0.11.6/slither/detectors/functions/arbitrary_send_eth.py` | 5,310 | 156 | `8c24fe9a50c7fa55` |
| 76 | `Slither-0.11.6/slither/detectors/functions/suicidal.py` | 2,646 | 89 | `1939eb68e171a36e` |
| 77 | `Slither-0.11.6/slither/detectors/operations/low_level_calls.py` | 2,550 | 70 | `59fcc09ecf7422d7` |
| 78 | `Slither-0.11.6/slither/detectors/operations/unused_return_values.py` | 5,029 | 117 | `6a27488ee5625285` |
| 79 | `Slither-0.11.6/slither/detectors/operations/unchecked_low_level_return_values.py` | 3,166 | 88 | `9d54c085c8fcfc7f` |
| 80 | `Slither-0.11.6/slither/detectors/variables/uninitialized_state_variables.py` | 5,875 | 151 | `f528ff8618d9e8bb` |
| 81 | `Slither-0.11.6/slither/detectors/variables/predeclaration_usage_local.py` | 6,986 | 170 | `8ff1115becf65512` |
| 82 | `Slither-0.11.6/slither/detectors/erc/erc20/arbitrary_send_erc20.py` | 3,914 | 93 | `1d40211bb819761a` |
| 83 | `Slither-0.11.6/slither/tools/upgradeability/__main__.py` | 13,183 | 382 | `b603bf980a12d824` |
| 84 | `Slither-0.11.6/slither/tools/upgradeability/checks/abstract_checks.py` | 5,233 | 163 | `91472b54b21d5f62` |
| 85 | `Slither-0.11.6/slither/tools/upgradeability/checks/all_checks.py` | 789 | 24 | `32e5ca2e52c5d883` |
| 86 | `Slither-0.11.6/slither/tools/upgradeability/checks/initialization.py` | 16,398 | 507 | `f14d142e738bae9c` |
| 87 | `Slither-0.11.6/slither/tools/upgradeability/checks/variables_order.py` | 9,589 | 313 | `6121373a147dd1f6` |
| 88 | `Slither-0.11.6/slither/tools/upgradeability/checks/constant.py` | 6,109 | 184 | `39e3586f1c1f2299` |
| 89 | `Slither-0.11.6/slither/tools/upgradeability/checks/functions_ids.py` | 5,601 | 181 | `26acf6e19c5c6938` |
| 90 | `Slither-0.11.6/slither/tools/upgradeability/checks/variable_initialization.py` | 1,508 | 49 | `ca9890f5e24f5616` |

说明：

- 行数按 LF 分行统计；CRLF 文件的回车符不计入行分隔。归档字节与行尾以此目录实际文件为准，SHA-256 清单按原始字节计算。完整 SHA-256 以 `SHA256SUMS.txt` 为准，表中只列前 16 位便于快速核对。
- 原文版权头与 `LICENSE`（AGPL-3.0）保留原样；引用或再分发请遵守该许可。
- 本目录 `README.md` 由项目自行补写（许可 MIT），不在 `SHA256SUMS.txt` 中。

<!-- kb-navigation:start -->

- [Slither-0.11.6/](Slither-0.11.6/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
