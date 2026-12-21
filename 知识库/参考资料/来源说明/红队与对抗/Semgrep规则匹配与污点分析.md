# Semgrep v1.190.0（固定提交归档）

本说明对应专题 [Semgrep 规则匹配与污点分析](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、校验结果、未执行声明与已知缺口。取得日期为 2026-12-21。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/semgrep/semgrep>（标签 `v1.190.0`） | Semgrep, Inc. 及贡献者（根目录 `COPYRIGHT` 随附） | 标签 `v1.190.0`，提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68` | GNU LGPL v2.1；根目录 `LICENSE`（GNU Lesser General Public License Version 2.1，26,526 字节）与 `COPYRIGHT`（`Copyright (C) 2019, 2020, 2021, 2022, 2023, 2024 Semgrep Inc.`，按 LGPL 2.1 分发）原文保留；所选源文件与文档未改动任何字符 | [上游原文/Semgrep-v1.190.0](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/上游原文/README.md)（文件位于专题 `上游原文/Semgrep-v1.190.0/`，说明见上游原文 README） | 共 90 个内容文件、1,962,005 字节、51,321 行：根目录与许可 6 个；规则 Schema 与选项 3 个；规则模型与解析（`src/rule/`、`src/parsing/`）13 个；模式匹配、常量传播、数据流与 IL（`src/matching/`、`src/analyzing/`、`src/il/`）16 个；匹配引擎与污点分析（`src/engine/`、`src/tainting/`）21 个；核心扫描、目标发现、忽略与预过滤（`src/core/`、`src/core_scan/`、`src/configuring/`、`src/targeting/`、`src/prefiltering/`）12 个；结果报告与 nosemgrep 抑制（`src/reporting/`）3 个；osemgrep 与 pysemgrep CLI（`src/osemgrep/`、`cli/src/semgrep/`）16 个。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/上游原文/README.md) 与 [SHA256SUMS.txt](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：只取与规则模型/公式解析、模式匹配与元变量、常量传播与 IL/CFG、svalue 数据流、污点规格与 OSS 污点分析、规则预过滤、目标发现与默认忽略、nosemgrep 抑制、结果 JSON 输出、CLI 配置与退出码直接相关的源文件、规则 ATD/YAML Schema、根目录许可与文档。未复制整仓，未检出 Git 历史，未归档测试、夹具、基准、生成物与未选目录。
- 原文按仓库相对路径原样存放于专题 `上游原文/Semgrep-v1.190.0/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区 `core.autocrlf=true` 将 LF 转为 CRLF；归档前后逐文件哈希与源克隆比对一致。本库补写的机制主文、五篇逐段注释、索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`v1.190.0` 是取得时 GitHub `releases/latest` 重定向到的发布标签；`git rev-parse HEAD` 与 `git describe --tags --exact-match HEAD` 均指向标签 `v1.190.0`，标签解引用 `v1.190.0^{}` 为提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`。该版本包含当前 OSS 仓库的 `src/rule/`、`src/parsing/`、`src/matching/`、`src/analyzing/`、`src/il/`、`src/engine/`、`src/tainting/`、`src/core_scan/`、`src/targeting/`、`src/prefiltering/`、`src/reporting/`、`src/osemgrep/` 与 `cli/src/semgrep/` 实现。固定该提交后，专题中所有行号与机制描述均以其为准。
- 许可注意：根目录为 LGPL-2.1，但所选文件 `cli/src/semgrep/semgrep_interfaces/rule_schema_v2.atd` 位于 `cli/src/semgrep/semgrep_interfaces/` 子目录；该子目录在固定提交中另有自己的 `LICENSE` 与 `NOTICE`（同为 GNU LGPL v2.1，`NOTICE` 版权行写 `Copyright (C) Semgrep, Inc.`，`LICENSE` 使用 FSF 新地址与不同排版）。这两个许可/声明文件不在 90 文件归档上限内，未复制；引用该子目录内容时需知悉其许可文本与根目录 LICENSE 不同源但同为 LGPL-2.1。归档的 `README.md`、`SECURITY.md`、`semgrep.opam`、`.semgrepignore`、规则 Schema/ATD 与源码文件均保留原样。
- 引用入口：[专题 README](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/README.md)、[机制与源码拆解](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/机制与源码拆解.md)、[检测映射](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/检测映射.md)、[拆解注释索引](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/拆解注释/README.md)、[上游原文 README](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/上游原文/README.md) 与 [SHA256SUMS.txt](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库其余源码与模块：`src/engine/Match_tainting_mode.ml` 之外的 Pro/跨文件模块（如 `Dataflow_tainting.ml`、`Taint_signature`、调用图/跨文件数据流/污点签名相关实现与所有 `Hook` 的外部提供者）、`Rule_fetching.ml`、`Cli_json_output.ml`、`Core_runner.ml`、`Text_output.ml`、`Autofix.ml`、`Analyze_pattern.ml`、`Analyze_spacegrep.ml`、`Parse_rule_*` 未选辅助模块、`src/core_scan/` 与 `src/osemgrep/` 其余文件、`cli/src/semgrep/` 其余 Python 模块 | 标签 `v1.190.0` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦 OSS 单文件规则匹配、常量/svalue 数据流、文件内污点数据流与扫描/结果链路。跨文件、跨函数、Pro 引擎能力在 README 中即被列为 Semgrep AppSec Platform 一侧，其实现不在 OSS 归档范围 | 主文与注释只在已归档调用点（如 `Hook.get ...`、`Match_tainting_mode.ml` 与注释中提及的 Pro 路径）描述静态可见的钩子与占位行为；未归档模块的内部实现、行号与行为未核对。`Match_tainting_mode.ml` 已归档用于对照 OSS 包装入口，但其调用到的 Pro 钩子实现未归档 |
| `tests/`、`testdata/`、`fixtures/`、`cli/tests/`、`benchmarks/` 等测试与基准目录（未逐一统计文件数与字节） | 标签 `v1.190.0` 中未选目录 | 本次为静态阅读，不执行测试/基准；按归档约定排除测试、夹具与生成物，且这些目录体量超出 90 文件上限 | 机制文与注释中的语义判断均直接来自归档源码；测试期望值、夹具与基准数据未引用、未核对 |
| 生成物与构建产物：编译器/依赖生成的数据表（如熵/字符统计等内嵌数据）、`semgrep-core` 预编译二进制、release 压缩包、CI 配置与开发脚本（`scripts/`、`.github/` 等） | 标签 `v1.190.0` 中未选部分 | 生成物与二进制不属于源码机制主线；本专题不安装、不构建、不运行二进制 | 只阅读归档源码中的生成物使用方式（如 `ReDoS.ml`、预过滤相关模块）；生成数据内容与二进制行为未核对 |
| `cli/src/semgrep/semgrep_interfaces/LICENSE` 与 `NOTICE`，以及该子目录其余文件、`interfaces/` 其余文件与上游 `semgrep-interfaces` 仓库 | 标签 `v1.190.0` 中未选部分 | 归档文件数固定为 90，优先保留机制源码与规则 Schema；子目录许可已在本文第一节说明差异 | `rule_schema_v2.atd` 已归档并节选；子目录 `LICENSE`/`NOTICE` 与其余接口定义未归档，许可文本差异仅在本文登记 |
| 规则仓库与 Registry 规则包（`p/...`、`r/...`、`s/...` 对应内容及 Semgrep AppSec Platform 后端）、远程配置/策略接口、fail-open 端点 | 未取得、未固定 | 规则仓库是独立上游，且注册表规则内容随平台变化，不属于固定源码提交；本专题不发起网络请求下载或验证规则/平台响应 | 主文与 01、05 注释只在 `config_resolver.py`、`error_handler.py`、`scan.py`、`ci.py` 等归档源码处描述 URL 构造、下载/回退与上报路径；规则内容、平台判定与远端响应未核对 |
| 第三方依赖与解析器：OCaml/opam 依赖、tree-sitter 语法、PCRE2、ATD 工具、Python 依赖（`click`、`requests`、`ruamel.yaml`、`jsonschema`、`rich`、`opentelemetry` 等） | 未归档；版本约束部分见归档 `semgrep.opam` | 属运行环境与第三方项目，非本仓库选定文件；本专题不安装依赖 | 主文与注释只按调用点、类型与配置描述交互；依赖内部实现、版本差异与真实运行行为未验证 |
| Sigma/YARA/Suricata 检测规则与查询语言（日志平台/EDR/SIEM 查询） | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/检测映射.md) 第 6 节以“查询与验证方向草稿”列出思路，明确不是可部署规则、未执行验证 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `semgrep/semgrep` 标签 `v1.190.0` 的提交 `59a2f3607a3f960ceec6f7e7f1d2b48292d15e68`。取得方式为稀疏浅克隆（`git clone --depth 1 --branch v1.190.0 --filter=blob:none --sparse`，随后稀疏检出所需源码、接口与 CLI 目录），仅取固定提交文件，未检出历史与其它分支；取得日期 2026-12-21。`git rev-parse HEAD` 已核对为该提交，`git describe --tags --exact-match HEAD` 已核对为 `v1.190.0`，标签解引用 `v1.190.0^{}` 与提交一致。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `Semgrep-v1.190.0/src/rule/Rule.ml`），每行以两空格分隔 hash 与路径、64 位小写十六进制、按路径排序，UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行，其自身 SHA-256 为 `62b5d8461946fa19e639ba3646441cd43df6cb80d115315b1d1ba21ee0780fda`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致（工作区因 `core.autocrlf=true` 可能呈 CRLF，不作为比对基准）。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、1,962,005 字节、51,321 行；单文件最大 `src/matching/Pattern_vs_code.ml`（158,452 字节），全部小于 5 MB。分组为根目录与许可 6 个 / 56,724 字节 / 991 行；规则 Schema 与选项 3 个 / 68,156 字节 / 2,205 行；规则模型与解析 13 个 / 199,576 字节 / 5,244 行；模式匹配、常量传播、数据流与 IL 16 个 / 487,522 字节 / 13,065 行；匹配引擎与污点分析 21 个 / 336,192 字节 / 8,761 行；核心扫描、目标发现、忽略与预过滤 12 个 / 193,760 字节 / 4,991 行；结果报告与 nosemgrep 抑制 3 个 / 46,136 字节 / 1,242 行；osemgrep 与 pysemgrep CLI 16 个 / 573,939 字节 / 14,822 行。逐文件明细见 [上游原文/README.md](../../../安全开发/应用安全工程/Semgrep规则匹配与污点分析/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记为 0、代码围栏配对、机制主文汉字数与二级章节数、五篇注释节选数（各篇 15～28 处）、检测映射二级章节数（7）与 C1～C9 行为链、剥离代码块后的本地相对链接解析与存在性、以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果全部通过。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录 `sub_semgrep/`，不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、上游文档对照与 SHA-256 校验。没有安装、编译、构建或启动 Semgrep、osemgrep、pysemgrep、semgrep-core、OCaml/opam/Python 依赖、任何规则引擎或测试/基准脚本；没有执行 `semgrep`/`osemgrep`/`semgrep ci`/`semgrep scan` 或任何等价命令，没有运行任何规则、模式匹配、常量传播、数据流、污点分析、nosemgrep、autofix、预过滤、扫描、测试或隔离验证；没有向 Semgrep Registry、Semgrep AppSec Platform、fail-open 端点或任何其他网络服务发起业务请求（仅从 GitHub 克隆固定标签并读取 Git 对象）。检测映射中的观测点、字段、判据、查询与验证方向、隔离验证设计，以及各篇注释中的误报/漏报、绕过、超时、退出码等判断，均是根据固定提交源码推理的草稿或静态观察，不是实测结果。

## 五、已知缺口

- **未归档代码造成的缺口**：`tests/`、`testdata/`、`fixtures/`、`benchmarks/`、仓库其余未选源码模块（包括 `Dataflow_tainting.ml`、跨文件/污点签名/调用图、`Rule_fetching.ml`、`Cli_json_output.ml`、`Core_runner.ml`、`Text_output.ml`、`Autofix.ml`、`Analyze_pattern.ml`、`Analyze_spacegrep.ml` 等）、`semgrep_interfaces/` 其余文件与子目录 `LICENSE`/`NOTICE`、生成数据、第三方依赖与闭源 Pro 二进制均未归档或未逐文件核对。主文与注释只在已归档调用点与文档明确处描述行为，不给出未归档文件的内部实现与行号；因此跨文件/跨函数污点传播、Pro 引擎实际行为、Registry 规则内容、测试期望与真实运行时结果均未核对。
- **许可与来源边界**：根目录 LGPL-2.1 与 `semgrep_interfaces/` 子目录自有 LGPL-2.1 许可文本并存，子目录 `LICENSE`/`NOTICE` 未随 90 文件归档；Registry 规则仓库与其规则许可、上游 `semgrep-interfaces` 仓库、模型/词法数据等独立产物未取得。本专题自写文本按项目约定采用 MIT，但与上游源码混排引用时的许可证合规解释需以实际发布方式复核。
- **源码与文档/注释差异（专题保留差异并以源码为准）**：
  - 根 `README.md` 把跨文件、跨函数与数据流可达性深挖能力归于 Semgrep AppSec Platform / Pro 一侧，而 OSS 归档中确实只看到单文件 `Core_scan`、`OSS` 污点模式与 `interfile_languages_used=[]`；文档中的“30+ 语言”只作定位，未逐语言核对解析器支持。
  - OCaml 侧 `Rule.sha256_of_rule` 仅对规则 id 取哈希（`src/rule/Rule.ml` 末尾注释说明与 Python 侧不同），Python 侧 `Rule.full_hash` 对去掉 `metadata` 后的规则 JSON 做规范化 SHA-256（`cli/src/semgrep/rule.py:242-253`）；两套实现不等价，不能互相替代校验规则内容。
  - `interfaces/Rule_options.atd` 的 OCaml 默认值注释与 Python 侧字段/默认值分别维护，文件头提示 Python 侧需同步默认字段；静态阅读可见两侧对选项的默认处理并不自动一致（部分选项仅在 OCaml 侧生效或名称不同）。
  - `Parse_rule.ml` 对未知 `mode` 的错误消息列出的允许值与后续新增模式存在文本差异；`Parse_rule.ml` 与 `Parse_rule_formula.ml` 中解析失败的回退逻辑（如无 `mode` 且无 `taint` 但含依赖公式时先按搜索解析再降级 SCA）属于源码路径，未运行验证边界输入。
  - 若干上游注释本身带有条件性/推测性说明（如 `Rule.ml` 对 sanitizer 标签化替代方案的讨论、`Taint_spec_preds.ml` 对历史传播 hack 的回顾、`OSS_match_tainting_mode.ml` 对无轨迹发现的日志），这些是作者注释而非本专题实测结论。
- **源码层面的静态观察/边界（仅据源码推断，未复现运行后果）**：
  - svalue 传播超时为 0.15 秒且超时后仍返回未收敛映射继续回填（`Dataflow_svalue.ml:519-535`、`Limits_semgrep.ml:33`）；污点 fixpoint 超时为 0.2 秒，超时由 `Taint_rule_inst.record_timeout` 按函数聚合并生成 `FixpointTimeout` 警告，`Core_error.split_fixpoint_timeouts` 将其从普通错误中拆分（`Core_error.ml:383-390`、`Limits_semgrep.ml:60`）。
  - 污点分析有 `taint_MAX_TAINTED_VARS=50`、`taint_MAX_OBJ_FIELDS=10`、`taint_MAX_TAINT_SET_SIZE=25`、`taint_MAX_POLY_OFFSET=1` 等静默上限与丢弃/截断分支（`Limits_semgrep.ml:60-81`、`OSS_taint_lval_env.ml:182-203`）；超过上限时可能出现漏报而无显式错误。
  - `transfer_instr` 在没有污点数据且变量未被触碰时会把赋值视作净化并清除左值污点（`OSS_dataflow_tainting.ml:1620-1645` 的“auto-cleaning taint”）；方法调用/未知副作用的 svalue 环境直接删除变量（`Dataflow_svalue.ml:432-461`）。
  - `Match_taint_spec.mk_requires_and_propagation_points_of_sink` 对无 `requires` 的汇默认要求 `PLabel default_source_label`，即 `__SOURCE__` 标签（`Match_taint_spec.ml:343-345`、`Rule.ml:378`）；`Taint.taints_satisfy_requires_for_finding` 在报告阶段忽略多态污点并只要求存在真实 `Src`，源码注释承认未检查函数被其他位置调用（`Taint.ml:632-674`）。
  - `Core_scan.filter_files_with_too_many_matches_and_transform_as_timeout` 按 `max_match_per_file=10_000` 整文件丢弃匹配并生成 `TooManyMatches` 错误与 `skipped_target`（`Core_scan.ml:160-241`、`Core_scan_config.ml:156`）；错误消息包含违规最多的规则模式串，输出层会截断（`Core_json_output.ml:529-535`）。
  - 目标默认忽略：无根 `.semgrepignore` 时使用内置清单，排除 `.git`、`node_modules/`、`vendor/`、`build/`、`test/`、`tests/` 等（`Semgrepignore.ml:103-142`、`default.semgrepignore:1-31`）；压缩/单行文件按空白频率 `<0.07` 或行频 `<0.001` 判定 `Minified` 跳过（`Skip_target.ml:45-126`）；超过 `--max-target-bytes` 的文件由 `Skip_target.is_big` 跳过（`Skip_target.ml:140-163`）。这些默认排除会造成安全扫描覆盖盲区，尤其测试目录与依赖目录中的示例代码不会被检查。
  - 预过滤：`Analyze_rule.prefilter_of_taint_rule` 在跨文件时返回 `None`，范围式源/汇会使对应约束整体取消，否则要求“能匹配某源且能匹配某汇”（`Analyze_rule.ml:317-376`）；`Regexp_prefilter.required_substrings` 解析失败时退化为无预过滤，最小字面量长度 3、重复展开上限 8（`Regexp_prefilter.ml:66-71,390-402`）。
  - nosemgrep：正则大小写不敏感、id 以逗号分隔、规则 id 支持后缀匹配；无 id 的 `nosemgrep` 会抑制该行所有规则；多 id 场景下源码注释明确旧行为会对每个 id 都报错，当前以 `List.length ids <= 1` 跳过这类错误（`Nosemgrep.ml:39-118,180-284`）；`Core_scan.post_nosemgrep` 仅在 `strict` 时保留相关错误（`Core_scan.ml:1111-1114`）。
  - 退出码：Python 侧常量含 0、1、2、3、4、5、7、8、13（`error.py:37-52`）；`output.py` 中 `error_on_findings` 在有未忽略命中时优先以 1 退出（`output.py:622-650`），`wrapper.py` 在 `--suppress-errors` 开启且退出码非 0/1 时向 fail-open 端点 POST（含凭据脱敏后的错误文本、`request_id`、`exit_code`，带 Bearer token 头）并把退出码改写为 0（`error_handler.py:102-146`、`commands/wrapper.py:105-123`），这是 CI 中可能“有错误但成功”的静态路径；`ci` 路径在依赖解析失败时固定退出 2，且审计模式不能覆盖该退出码（`commands/ci.py:1643-1702`）。
  - osemgrep 入口：`Scan_subcommand.exit_code_of_errors` 只取 `List.rev errors` 的最后一个错误来决定退出码（`Scan_subcommand.ml:121-151`）；`--strict` 下警告级错误也参与非零退出；致命规则错误经 `output_and_exit_from_fatal_core_errors_exn` 以 `missing_config` 退出码处理（`Scan_subcommand.ml:160-196,654-660`）。
  - 上游 `semgrep-core` 参数：`core_runner` 仅在 `optimizations != "none"` 时追加 `-fast`（`core_runner.py:1146-1147`），并把 `-timeout`、`-timeout_threshold`、`-max_memory` 直接传给核心；`parse_core_output` 在核心非零退出时会解析 JSON 错误并调用 `_fail` 抛出（`core_runner.py:680-791`）。以上参数交互与错误路径未在真实核心上执行验证。
