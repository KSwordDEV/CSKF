# 上游原文说明：Semgrep v1.190.0

本目录是专题 [Semgrep 规则匹配与污点分析](../README.md) 的上游原文归档。内容为 GitHub 仓库 `semgrep/semgrep` 标签 `v1.190.0`（提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`）的 90 个选定文件，按仓库相对路径原样保存在 `Semgrep-v1.190.0/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-21。

## 固定版本与许可

- 上游：<https://github.com/semgrep/semgrep>，标签 `v1.190.0`，提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`。标签 `v1.190.0` 是取得时 GitHub `releases/latest` 重定向指向的发布标签，`git rev-parse HEAD` 与标签解引用 `v1.190.0^{}` 均指向该提交。
- 根目录许可：GNU LGPL v2.1。归档随附 `Semgrep-v1.190.0/LICENSE`（GNU Lesser General Public License Version 2.1，26,526 字节）与 `Semgrep-v1.190.0/COPYRIGHT`（声明 `Copyright (C) 2019, 2020, 2021, 2022, 2023, 2024 Semgrep Inc.`，并按 LGPL 2.1 分发；同时说明部分文件源自外部兼容许可并保留原声明）。
- 子目录许可差异：所选文件 `cli/src/semgrep/semgrep_interfaces/rule_schema_v2.atd` 位于 `semgrep_interfaces/` 子目录，该目录在固定提交中另有自己的 `LICENSE` 与 `NOTICE`（同为 GNU LGPL v2.1，`NOTICE` 版权行写 `Copyright (C) Semgrep, Inc.`，`LICENSE` 使用 FSF 新地址文本）。这两个文件不在本专题 90 文件归档上限内，未复制；其存在与差异已在[来源说明](../../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)登记。
- 上游代码与文档保持原样；本专题补写的机制主文、五篇逐段注释、索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游代码的 LGPL-2.1 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)。

## 选取与排除

- 选取原则：围绕“规则模型与解析 → 模式匹配与元变量 → 常量传播与数据流 → 污点分析 → 扫描执行、目标忽略、预过滤与结果/退出码”这条主线，选取直接参与这些机制的原始源码、规则 schema 与规则选项定义、根目录文档与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录与许可（6 个）：`LICENSE`、`COPYRIGHT`、`README.md`、`SECURITY.md`、`semgrep.opam`、`.semgrepignore`；
  - 规则 Schema 与选项（3 个）：`interfaces/Rule_options.atd`、`cli/src/semgrep/semgrep_interfaces/rule_schema_v2.atd`、`cli/src/semgrep/semgrep_interfaces/rule_schema_v1.yaml`；
  - 规则模型与解析（13 个）：`src/rule/` 下 `Rule.ml`、`Xpattern.ml`、`Pattern.ml`、`Rule_error.ml`、`Mvar.ml`；`src/parsing/` 下 `Parse_rule.ml`、`Parse_rule_formula.ml`、`Parse_rule_helpers.ml`、`Parse_pattern.ml`、`Parse_target.ml`、`Check_pattern.ml`、`Parse_metavariable_type.ml`、`Rule_file.ml`；
  - 模式匹配、常量传播、数据流与 IL（16 个）：`src/matching/` 下 `Match_patterns.ml`、`Pattern_vs_code.ml`、`Matching_generic.ml`、`Normalize_generic.ml`、`SubAST_generic.ml`；`src/analyzing/` 下 `AST_to_IL.ml`、`CFG_build.ml`、`Constant_propagation.ml`、`Dataflow_core.ml`、`Dataflow_svalue.ml`、`Dataflow_var_env.ml`、`Eval_il_partial.ml`、`Eval_generic_partial.ml`；`src/il/` 下 `IL.ml`、`CFG.ml`、`Fun_CFG.ml`；
  - 匹配引擎与污点分析（21 个）：`src/engine/` 下 `Match_rules.ml`、`Match_search_mode.ml`、`Match_tainting_mode.ml`、`Match_taint_spec.ml`、`OSS_match_tainting_mode.ml`、`Metavariable_pattern.ml`、`Metavariable_regex.ml`、`Metavariable_analysis.ml`、`Eval_generic.ml`、`Range_with_metavars.ml`、`ReDoS.ml`、`Match_env.ml`；`src/tainting/` 下 `Taint.ml`、`Taint_rule_inst.ml`、`Taint_spec_match.ml`、`Taint_spec_preds.ml`、`Taint_lambdas.ml`、`OSS_dataflow_tainting.ml`、`OSS_taint_effects.ml`、`OSS_taint_input_env.ml`、`OSS_taint_lval_env.ml`；
  - 核心扫描、目标发现、忽略与预过滤（12 个）：`src/core/` 下 `Core_error.ml`、`Core_result.ml`、`Metavariable.ml`；`src/core_scan/` 下 `Core_scan.ml`、`Core_scan_config.ml`；`src/configuring/Limits_semgrep.ml`；`src/targeting/` 下 `Semgrepignore.ml`、`default.semgrepignore`、`Skip_target.ml`、`Find_targets.ml`；`src/prefiltering/` 下 `Analyze_rule.ml`、`Regexp_prefilter.ml`；
  - 结果报告与 nosemgrep 抑制（3 个）：`src/reporting/` 下 `Nosemgrep.ml`、`Core_json_output.ml`、`Core_text_output.ml`；
  - osemgrep 与 pysemgrep CLI（16 个）：`src/osemgrep/cli_scan/` 下 `Scan_CLI.ml`、`Scan_subcommand.ml`；`src/osemgrep/cli_ci/` 下 `Ci_subcommand.ml`、`Eval_ci_action.ml`；`cli/src/semgrep/` 下 `nosemgrep.py`、`config_resolver.py`、`core_runner.py`、`commands/scan.py`、`commands/ci.py`、`run_scan.py`、`output.py`、`error.py`、`error_handler.py`、`rule.py`、`rule_match.py`、`commands/wrapper.py`。
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)）：仓库其余目录（`tests/`、`testdata/`、`fixtures/`、`benchmarks/`、`scripts/`、`docs/` 未选部分、`interfaces/` 其余文件、`cli/` 其余文件、`src/` 其余模块、生成物如 `src/engine/Entropy_data.ml` 或测试夹具等）；跨文件、跨函数与 Pro 引擎相关实现（`Pro` 钩子的外部提供者、Semgrep AppSec Platform 侧逻辑、跨文件数据流/污点签名/调用图模块）；`cli/src/semgrep/semgrep_interfaces/LICENSE` 与 `NOTICE`；规则仓库（Registry）中的规则集合、第三方解析器依赖与预编译二进制；Sigma/YARA/Suricata 检测规则与平台查询。测试、夹具、生成物与超限文件均未复制。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主 `core.autocrlf=true` 将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致。

## 分组体量

总计 90 个上游文件、1,962,005 字节、51,321 行；单文件最大 `src/matching/Pattern_vs_code.ml`（158,452 字节），全部小于 5 MB。下表的分组、字节与行数均由归档文件实际内容统计（行数按换行切分计数），不含本 README 与 `SHA256SUMS.txt`：

| 分组 | 文件数 | 字节数 | 行数 |
|---|---:|---:|---:|
| 根目录与许可 | 6 | 56,724 | 991 |
| 规则 Schema 与选项 | 3 | 68,156 | 2,205 |
| 规则模型与解析（src/rule、src/parsing） | 13 | 199,576 | 5,244 |
| 模式匹配、常量传播、数据流与 IL（src/matching、src/analyzing、src/il） | 16 | 487,522 | 13,065 |
| 匹配引擎与污点分析（src/engine、src/tainting） | 21 | 336,192 | 8,761 |
| 核心扫描、目标发现、忽略与预过滤（src/core、src/core_scan、src/configuring、src/targeting、src/prefiltering） | 12 | 193,760 | 4,991 |
| 结果报告与 nosemgrep 抑制（src/reporting） | 3 | 46,136 | 1,242 |
| osemgrep 与 pysemgrep CLI（src/osemgrep、cli/src/semgrep） | 16 | 573,939 | 14,822 |
| **合计** | **90** | **1,962,005** | **51,321** |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>Semgrep-v1.190.0/<相对路径>`，按路径字典序排序；它列出 `Semgrep-v1.190.0/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，其 SHA-256 为 `62b5d8461946fa19e639ba3646441cd43df6cb80d115315b1d1ba21ee0780fda`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录，不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `Semgrep-v1.190.0/<路径>`），字节与行数按归档文件实际内容统计（行数按换行切分计数）：

### 根目录与许可（6 个）

- `LICENSE` — 26,526 字节 / 504 行
- `COPYRIGHT` — 694 字节 / 16 行
- `README.md` — 20,608 字节 / 237 行
- `SECURITY.md` — 367 字节 / 13 行
- `semgrep.opam` — 6,714 字节 / 168 行
- `.semgrepignore` — 1,815 字节 / 53 行

### 规则 Schema 与选项（3 个）

- `interfaces/Rule_options.atd` — 8,967 字节 / 203 行
- `cli/src/semgrep/semgrep_interfaces/rule_schema_v2.atd` — 23,417 字节 / 741 行
- `cli/src/semgrep/semgrep_interfaces/rule_schema_v1.yaml` — 35,772 字节 / 1,261 行

### 规则模型与解析（src/rule、src/parsing）（13 个）

- `src/rule/Rule.ml` — 38,843 字节 / 1,000 行
- `src/rule/Xpattern.ml` — 3,488 字节 / 87 行
- `src/rule/Pattern.ml` — 2,721 字节 / 76 行
- `src/rule/Rule_error.ml` — 7,485 字节 / 188 行
- `src/rule/Mvar.ml` — 2,936 字节 / 80 行
- `src/parsing/Parse_rule.ml` — 54,792 字节 / 1,436 行
- `src/parsing/Parse_rule_formula.ml` — 39,504 字节 / 1,030 行
- `src/parsing/Parse_rule_helpers.ml` — 20,525 字节 / 529 行
- `src/parsing/Parse_pattern.ml` — 11,145 字节 / 293 行
- `src/parsing/Parse_target.ml` — 11,340 字节 / 314 行
- `src/parsing/Check_pattern.ml` — 2,116 字节 / 98 行
- `src/parsing/Parse_metavariable_type.ml` — 3,063 字节 / 73 行
- `src/parsing/Rule_file.ml` — 1,618 字节 / 40 行

### 模式匹配、常量传播、数据流与 IL（src/matching、src/analyzing、src/il）（16 个）

- `src/matching/Match_patterns.ml` — 30,835 字节 / 774 行
- `src/matching/Pattern_vs_code.ml` — 158,452 字节 / 4,158 行
- `src/matching/Matching_generic.ml` — 32,239 字节 / 877 行
- `src/matching/Normalize_generic.ml` — 2,899 字节 / 81 行
- `src/matching/SubAST_generic.ml` — 12,842 字节 / 427 行
- `src/analyzing/AST_to_IL.ml` — 105,372 字节 / 2,819 行
- `src/analyzing/CFG_build.ml` — 21,616 字节 / 544 行
- `src/analyzing/Constant_propagation.ml` — 27,656 字节 / 708 行
- `src/analyzing/Dataflow_core.ml` — 7,785 字节 / 224 行
- `src/analyzing/Dataflow_svalue.ml` — 20,389 字节 / 562 行
- `src/analyzing/Dataflow_var_env.ml` — 3,265 字节 / 96 行
- `src/analyzing/Eval_il_partial.ml` — 14,649 字节 / 400 行
- `src/analyzing/Eval_generic_partial.ml` — 18,239 字节 / 528 行
- `src/il/IL.ml` — 23,171 字节 / 646 行
- `src/il/CFG.ml` — 2,178 字节 / 63 行
- `src/il/Fun_CFG.ml` — 5,935 字节 / 158 行

### 匹配引擎与污点分析（src/engine、src/tainting）（21 个）

- `src/engine/Match_rules.ml` — 14,584 字节 / 368 行
- `src/engine/Match_search_mode.ml` — 45,352 字节 / 1,170 行
- `src/engine/Match_tainting_mode.ml` — 647 字节 / 18 行
- `src/engine/Match_taint_spec.ml` — 32,080 字节 / 844 行
- `src/engine/OSS_match_tainting_mode.ml` — 19,650 字节 / 517 行
- `src/engine/Metavariable_pattern.ml` — 14,873 字节 / 331 行
- `src/engine/Metavariable_regex.ml` — 4,065 字节 / 103 行
- `src/engine/Metavariable_analysis.ml` — 2,169 字节 / 55 行
- `src/engine/Eval_generic.ml` — 26,099 字节 / 651 行
- `src/engine/Range_with_metavars.ml` — 7,093 字节 / 175 行
- `src/engine/ReDoS.ml` — 6,743 字节 / 220 行
- `src/engine/Match_env.ml` — 7,918 字节 / 194 行
- `src/tainting/Taint.ml` — 29,708 字节 / 781 行
- `src/tainting/Taint_rule_inst.ml` — 4,677 字节 / 129 行
- `src/tainting/Taint_spec_match.ml` — 7,998 字节 / 200 行
- `src/tainting/Taint_spec_preds.ml` — 3,964 字节 / 95 行
- `src/tainting/Taint_lambdas.ml` — 9,735 字节 / 275 行
- `src/tainting/OSS_dataflow_tainting.ml` — 70,900 字节 / 1,825 行
- `src/tainting/OSS_taint_effects.ml` — 6,486 字节 / 204 行
- `src/tainting/OSS_taint_input_env.ml` — 5,797 字节 / 153 行
- `src/tainting/OSS_taint_lval_env.ml` — 15,654 字节 / 453 行

### 核心扫描、目标发现、忽略与预过滤（src/core、src/core_scan、src/configuring、src/targeting、src/prefiltering）（12 个）

- `src/core/Core_error.ml` — 14,307 字节 / 413 行
- `src/core/Core_result.ml` — 16,063 字节 / 440 行
- `src/core/Metavariable.ml` — 8,206 字节 / 241 行
- `src/core_scan/Core_scan.ml` — 46,989 字节 / 1,144 行
- `src/core_scan/Core_scan_config.ml` — 5,696 字节 / 166 行
- `src/configuring/Limits_semgrep.ml` — 3,847 字节 / 81 行
- `src/targeting/Semgrepignore.ml` — 5,272 字节 / 142 行
- `src/targeting/default.semgrepignore` — 443 字节 / 31 行
- `src/targeting/Skip_target.ml` — 14,478 字节 / 404 行
- `src/targeting/Find_targets.ml` — 45,808 字节 / 1,115 行
- `src/prefiltering/Analyze_rule.ml` — 16,298 字节 / 412 行
- `src/prefiltering/Regexp_prefilter.ml` — 16,353 字节 / 402 行

### 结果报告与 nosemgrep 抑制（src/reporting）（3 个）

- `src/reporting/Nosemgrep.ml` — 11,988 字节 / 314 行
- `src/reporting/Core_json_output.ml` — 29,037 字节 / 807 行
- `src/reporting/Core_text_output.ml` — 5,111 字节 / 121 行

### osemgrep 与 pysemgrep CLI（src/osemgrep、cli/src/semgrep）（16 个）

- `src/osemgrep/cli_scan/Scan_CLI.ml` — 68,483 字节 / 1,851 行
- `src/osemgrep/cli_scan/Scan_subcommand.ml` — 31,274 字节 / 773 行
- `src/osemgrep/cli_ci/Ci_subcommand.ml` — 43,647 字节 / 1,165 行
- `src/osemgrep/cli_ci/Eval_ci_action.ml` — 1,304 字节 / 35 行
- `cli/src/semgrep/nosemgrep.py` — 2,323 字节 / 61 行
- `cli/src/semgrep/config_resolver.py` — 41,869 字节 / 1,109 行
- `cli/src/semgrep/core_runner.py` — 58,958 字节 / 1,491 行
- `cli/src/semgrep/commands/scan.py` — 43,558 字节 / 1,276 行
- `cli/src/semgrep/commands/ci.py` — 74,163 字节 / 1,725 行
- `cli/src/semgrep/run_scan.py` — 90,413 字节 / 2,327 行
- `cli/src/semgrep/output.py` — 41,273 字节 / 959 行
- `cli/src/semgrep/error.py` — 27,241 字节 / 710 行
- `cli/src/semgrep/error_handler.py` — 4,840 字节 / 146 行
- `cli/src/semgrep/rule.py` — 12,305 字节 / 350 行
- `cli/src/semgrep/rule_match.py` — 27,637 字节 / 716 行
- `cli/src/semgrep/commands/wrapper.py` — 4,651 字节 / 128 行

## 引用与未执行声明

- 引用入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md)、[来源说明](../../../../参考资料/来源说明/红队与对抗/Semgrep规则匹配与污点分析.md)。
- 本归档只做静态阅读、原文抽取与 SHA-256 校验；没有安装、编译、启动或执行 Semgrep、osemgrep、pysemgrep、semgrep-core、任何测试脚本、规则扫描、命令或 Sigma/YARA/Suricata 规则。上游原文的完整性只证明文件字节与固定提交一致，不代表任何运行行为已被验证。

<!-- kb-navigation:start -->

- [Semgrep-v1.190.0/](Semgrep-v1.190.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
