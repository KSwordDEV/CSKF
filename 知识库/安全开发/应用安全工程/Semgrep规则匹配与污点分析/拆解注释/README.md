# 拆解注释目录说明

本目录是 Semgrep 规则匹配与污点分析专题的逐段中文注释，共 5 篇。每篇都绑定 `上游原文/` 下固定提交文件的实际行号：每个小节先给出对应固定提交的原文代码块（由构建脚本按节选标记从归档原文抽取，带语言标注），随后以中文段落解释该段源码的行为、默认值、分支、调用关系与可见边界。所有代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符；上游原文与中文补写分文件保存。只做静态阅读，未安装、编译、导入或运行 Semgrep、osemgrep、pysemgrep、semgrep-core、任何测试脚本、扫描或规则。

## 篇目与对应上游

固定上游：<https://github.com/semgrep/semgrep>，标签 `v1.190.0`，提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`，根目录许可 GNU LGPL v2.1。下表“覆盖文件与行号范围”均相对 `上游原文/Semgrep-v1.190.0/`，行号为该固定提交文件的行号。

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
|---|---:|---:|---|
| [01 规则加载与配置解析注释](01-规则加载与配置解析注释.md) | 28 | 12 | `README.md:45-56`<br>`README.md:200-208`<br>`src/rule/Xpattern.ml:25-46`<br>`src/rule/Xpattern.ml:49-63`<br>`src/rule/Rule.ml:63-96`<br>`src/rule/Rule.ml:118-139`<br>`src/rule/Rule.ml:811-845`<br>`src/rule/Rule.ml:884-917`<br>`src/rule/Rule.ml:933-945`<br>`src/rule/Rule.ml:951-981`<br>`src/rule/Rule_error.ml:46-60`<br>`src/parsing/Parse_rule.ml:1002-1009`<br>`src/parsing/Parse_rule.ml:1052-1062`<br>`src/parsing/Parse_rule.ml:1121-1143`<br>`src/parsing/Parse_rule.ml:1080-1099`<br>`src/parsing/Parse_rule_formula.ml:773-781`<br>`src/parsing/Parse_rule_formula.ml:836-862`<br>`src/parsing/Parse_rule_helpers.ml:498-515`<br>`src/parsing/Rule_file.ml:23-40`<br>`interfaces/Rule_options.atd:36-76`<br>`cli/src/semgrep/config_resolver.py:130-170`<br>`cli/src/semgrep/config_resolver.py:202-237`<br>`cli/src/semgrep/config_resolver.py:650-713`<br>`cli/src/semgrep/config_resolver.py:947-981`<br>`cli/src/semgrep/config_resolver.py:984-996`<br>`cli/src/semgrep/rule.py:48-77`<br>`cli/src/semgrep/rule.py:168-180`<br>`cli/src/semgrep/semgrep_interfaces/rule_schema_v1.yaml:1-14` |
| [02 模式匹配与元变量注释](02-模式匹配与元变量注释.md) | 28 | 9 | `src/matching/Match_patterns.ml:37-43`<br>`src/matching/Match_patterns.ml:147-177`<br>`src/matching/Match_patterns.ml:326-341`<br>`src/matching/Match_patterns.ml:436-480`<br>`src/matching/Matching_generic.ml:113-120`<br>`src/matching/Matching_generic.ml:157-179`<br>`src/matching/Matching_generic.ml:253-262`<br>`src/matching/Matching_generic.ml:402-425`<br>`src/matching/Matching_generic.ml:607-639`<br>`src/matching/Matching_generic.ml:641-685`<br>`src/matching/Pattern_vs_code.ml:886-915`<br>`src/matching/Pattern_vs_code.ml:984-1001`<br>`src/matching/Pattern_vs_code.ml:1015-1044`<br>`src/matching/Pattern_vs_code.ml:1049-1060`<br>`src/engine/Match_search_mode.ml:110-136`<br>`src/engine/Match_search_mode.ml:690-702`<br>`src/engine/Match_search_mode.ml:804-833`<br>`src/engine/Match_search_mode.ml:974-1004`<br>`src/engine/Match_search_mode.ml:1005-1028`<br>`src/engine/Match_search_mode.ml:1030-1050`<br>`src/engine/Match_search_mode.ml:1052-1080`<br>`src/engine/Match_search_mode.ml:1103-1143`<br>`src/engine/Match_search_mode.ml:1150-1170`<br>`src/engine/Metavariable_regex.ml:77-103`<br>`src/engine/Metavariable_pattern.ml:104-175`<br>`src/engine/Eval_generic.ml:615-626`<br>`src/engine/Range_with_metavars.ml:153-174`<br>`src/engine/ReDoS.ml:183-220` |
| [03 常量传播与数据流注释](03-常量传播与数据流注释.md) | 28 | 11 | `src/analyzing/Constant_propagation.ml:160-172`<br>`src/analyzing/Constant_propagation.ml:174-181`<br>`src/analyzing/Constant_propagation.ml:464-485`<br>`src/analyzing/Constant_propagation.ml:556-580`<br>`src/analyzing/Constant_propagation.ml:649-662`<br>`src/analyzing/Constant_propagation.ml:665-689`<br>`src/analyzing/Constant_propagation.ml:697-707`<br>`src/analyzing/Dataflow_core.ml:139-165`<br>`src/analyzing/Dataflow_core.ml:177-191`<br>`src/analyzing/Dataflow_svalue.ml:367-392`<br>`src/analyzing/Dataflow_svalue.ml:432-461`<br>`src/analyzing/Dataflow_svalue.ml:519-535`<br>`src/analyzing/Dataflow_svalue.ml:546-562`<br>`src/analyzing/Dataflow_var_env.ml:25-57`<br>`src/analyzing/Eval_generic_partial.ml:42-56`<br>`src/analyzing/Eval_generic_partial.ml:108-156`<br>`src/analyzing/Eval_il_partial.ml:33-46`<br>`src/analyzing/Eval_il_partial.ml:56-75`<br>`src/analyzing/Eval_il_partial.ml:311-352`<br>`src/analyzing/AST_to_IL.ml:103-132`<br>`src/analyzing/AST_to_IL.ml:138-168`<br>`src/analyzing/AST_to_IL.ml:2805-2819`<br>`src/analyzing/CFG_build.ml:494-544`<br>`src/il/IL.ml:279-311`<br>`src/il/IL.ml:388-403`<br>`src/il/IL.ml:439-476`<br>`src/il/CFG.ml:26-63`<br>`src/configuring/Limits_semgrep.ml:30-55` |
| [04 污点分析与调用追踪注释](04-污点分析与调用追踪注释.md) | 28 | 12 | `src/rule/Rule.ml:254-300`<br>`src/rule/Rule.ml:301-375`<br>`src/parsing/Parse_rule.ml:273-327`<br>`src/parsing/Parse_rule.ml:329-367`<br>`src/parsing/Parse_rule.ml:459-521`<br>`src/parsing/Parse_rule.ml:649-693`<br>`src/tainting/Taint.ml:78-115`<br>`src/tainting/Taint.ml:231-250`<br>`src/tainting/Taint.ml:579-645`<br>`src/tainting/Taint.ml:647-683`<br>`src/tainting/Taint_rule_inst.ml:75-110`<br>`src/tainting/Taint_spec_preds.ml:35-60`<br>`src/engine/Match_taint_spec.ml:242-266`<br>`src/engine/Match_taint_spec.ml:299-357`<br>`src/engine/Match_taint_spec.ml:450-471`<br>`src/engine/OSS_match_tainting_mode.ml:106-151`<br>`src/engine/OSS_match_tainting_mode.ml:172-255`<br>`src/engine/OSS_match_tainting_mode.ml:277-310`<br>`src/engine/OSS_match_tainting_mode.ml:314-360`<br>`src/engine/OSS_match_tainting_mode.ml:394-439`<br>`src/tainting/OSS_dataflow_tainting.ml:1547-1578`<br>`src/tainting/OSS_dataflow_tainting.ml:1580-1650`<br>`src/tainting/OSS_dataflow_tainting.ml:1783-1820`<br>`src/tainting/OSS_taint_lval_env.ml:182-246`<br>`src/tainting/OSS_taint_lval_env.ml:304-345`<br>`src/tainting/OSS_taint_input_env.ml:106-148`<br>`src/tainting/Taint_lambdas.ml:26-43`<br>`src/configuring/Limits_semgrep.ml:57-81` |
| [05 扫描执行与结果抑制注释](05-扫描执行与结果抑制注释.md) | 26 | 16 | `src/osemgrep/cli_scan/Scan_CLI.ml:45-80`<br>`src/osemgrep/cli_scan/Scan_CLI.ml:86-109`<br>`src/osemgrep/cli_scan/Scan_CLI.ml:413-438`<br>`src/core_scan/Core_scan_config.ml:95-133`<br>`src/core_scan/Core_scan_config.ml:140-166`<br>`src/core_scan/Core_scan.ml:160-241`<br>`src/core_scan/Core_scan.ml:926-951`<br>`src/core_scan/Core_scan.ml:982-1043`<br>`src/core_scan/Core_scan.ml:1126-1140`<br>`src/targeting/Semgrepignore.ml:103-142`<br>`src/targeting/default.semgrepignore:1-31`<br>`src/targeting/Skip_target.ml:92-126`<br>`src/prefiltering/Analyze_rule.ml:317-376`<br>`src/core/Core_error.ml:150-165`<br>`src/core/Core_error.ml:347-390`<br>`src/core/Core_result.ml:105-129`<br>`src/reporting/Nosemgrep.ml:180-214`<br>`src/reporting/Nosemgrep.ml:290-314`<br>`src/reporting/Core_json_output.ml:449-490`<br>`src/reporting/Core_json_output.ml:755-800`<br>`cli/src/semgrep/core_runner.py:1090-1160`<br>`cli/src/semgrep/core_runner.py:1270-1310`<br>`cli/src/semgrep/error.py:37-52`<br>`cli/src/semgrep/output.py:622-650`<br>`cli/src/semgrep/commands/wrapper.py:37-127`<br>`cli/src/semgrep/commands/ci.py:1643-1702` |
| **合计** | **138** | — | — |

上表由构建脚本根据五篇注释中的节选标记自动生成，节选数与每处 `路径:起-止` 行号范围均与正文一致；各篇开头声明的节选数与表中数字相同。

## 与主文的对应关系

| 注释篇目 | 主题 | 对应主文章节 |
| --- | --- | --- |
| [01-规则加载与配置解析注释.md](01-规则加载与配置解析注释.md) | 规则数据来源、Xpattern/Rule 模型、公式解析、选项默认值、Python 配置解析与规则对象 | [机制与源码拆解.md](../机制与源码拆解.md) 第 1、2、3 章 |
| [02-模式匹配与元变量注释.md](02-模式匹配与元变量注释.md) | 匹配单子、元变量绑定、`Pattern_vs_code` 等价分支、搜索模式公式求值、`metavariable-pattern`/`metavariable-regex`、条件过滤与 ReDoS | [机制与源码拆解.md](../机制与源码拆解.md) 第 4、5、11、14 章 |
| [03-常量传播与数据流注释.md](03-常量传播与数据流注释.md) | 基本常量传播、svalue 前向数据流、变量环境、部分求值与整数语义、AST→IL、CFG 与限制常量 | [机制与源码拆解.md](../机制与源码拆解.md) 第 7、8、14 章 |
| [04-污点分析与调用追踪注释.md](04-污点分析与调用追踪注释.md) | 污点规格模型与解析、标签前置条件、传播点与汇条件、OSS 污点匹配与 transfer、auto-clean、lval 环境与 lambda 跟踪 | [机制与源码拆解.md](../机制与源码拆解.md) 第 9、10、11、14 章 |
| [05-扫描执行与结果抑制注释.md](05-扫描执行与结果抑制注释.md) | CLI 配置、核心扫描配置与匹配上限、目标忽略与预过滤、错误与结果模型、nosemgrep 抑制、JSON 输出、pysemgrep 核心调用与退出码 | [机制与源码拆解.md](../机制与源码拆解.md) 第 11、12、13 章 |

## 使用说明

- 先读 [机制与源码拆解.md](../机制与源码拆解.md) 了解整体结构，再按主题选读本目录篇目；观测面、字段与检测方向见 [检测映射.md](../检测映射.md)，上游清单与校验见 [上游原文/README.md](../上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 行号对应固定提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`，不复用上游当前默认分支；需要核对原文时打开 `上游原文/Semgrep-v1.190.0/<路径>` 按行号对照；原文与中文补写分文件保存，补写未改动上游字符。
- 每篇末尾都有“静态观察与未执行声明”，总结该篇读到的语义边界；注释中凡标明“静态推断”“未执行”“未实测”的结论均未在运行环境复现。
- 本目录全部篇目的“未安装、未编译、未运行”声明一致：其中的匹配语义、数据流收敛、超时/截断、误报/漏报与退出码判断均来自固定提交源码的文本阅读，不作实测结论。

## 复验方法

1. 校验原文完整性：进入 `上游原文/` 目录，使用 `sha256sum -c SHA256SUMS.txt`，或用 Python `hashlib.sha256` 逐行读取 `SHA256SUMS.txt` 并对其余列路径计算比对；应得到 90 个文件全部一致、无缺失或多余。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与其自身；其自身为 UTF-8 无 BOM、LF 换行，SHA-256 为 `62b5d8461946fa19e639ba3646441cd43df6cb80d115315b1d1ba21ee0780fda`。
2. 校验提交一致：在取得克隆目录执行 `git -C <克隆目录> rev-parse HEAD`，应为 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`；`git -C <克隆目录> describe --tags --exact-match` 应为 `v1.190.0`。归档文件来自该提交的 Git blob，而非工作区副本。
3. 校验节选与行号：按每篇每节的节选标记或构建后题注中的 `路径:起-止` 打开 `上游原文/Semgrep-v1.190.0/<路径>`，核对代码块与原文第起行至止行逐行一致；代码块由构建脚本抽取生成，不手工改写；若行号或内容不符，以归档原文与 `SHA256SUMS.txt` 为准并记录差异。
4. 校验篇目与节选数：五篇注释中每篇的节选标记数应与上表“节选数”一致（各篇范围 15～28 处），每篇篇名、主题与上表对应；主文二级章节应为 15 章（见 [机制与源码拆解.md](../机制与源码拆解.md)）。
5. 链接与格式复验：剥离代码块后检查本目录与专题其它文档的相对链接是否指向仓库内实际存在且未被忽略的文件；本目录 README 的相邻链接（`../机制与源码拆解.md`、`../检测映射.md`、`../上游原文/README.md`、`../上游原文/SHA256SUMS.txt` 等）均应可解析。检查文件为 UTF-8 无 BOM、LF 换行，且禁用标记为 0。
6. 本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Semgrep 及其依赖；仅登记未复制的来源与许可差异见[来源说明](../../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)。

<!-- kb-navigation:start -->

- [01-规则加载与配置解析注释.md](01-规则加载与配置解析注释.md)
- [02-模式匹配与元变量注释.md](02-模式匹配与元变量注释.md)
- [03-常量传播与数据流注释.md](03-常量传播与数据流注释.md)
- [04-污点分析与调用追踪注释.md](04-污点分析与调用追踪注释.md)
- [05-扫描执行与结果抑制注释.md](05-扫描执行与结果抑制注释.md)

<!-- kb-navigation:end -->
