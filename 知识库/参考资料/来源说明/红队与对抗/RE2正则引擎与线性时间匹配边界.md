# RE2 正则引擎与线性时间匹配边界（RE2 2026-12-08，固定提交归档）

本说明对应专题 [RE2 正则引擎与线性时间匹配边界](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-22。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 RE2、Abseil、CMake、Bazel、Python、pybind11、测试与基准工具、任何依赖库、正则匹配或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/google/re2>（标签 `2026-12-08`） | Google 与 RE2 Authors | annotated 标签对象 `6f8bafe83cf30e708f93e3acb6517fc1818df15b`，解引用提交 `bacc11854a14cb9dc628f95a489c611a15268431`，提交作者 Russ Cox，作者与提交时间 `2026-12-07T19:57:59-08:00`，提交消息 `re2: prepare to tag 2026-12-08 (#712)` | BSD 3-Clause；根目录 `LICENSE`（27 行、1,558 字节，`Copyright (c) 2009 The RE2 Authors. All rights reserved.`）原文保留；`python/LICENSE` 为 Python 绑定目录独立许可文件（10 字节、1 行，上游原文件不以换行结尾）；`README.md` 与 `SECURITY.md` 保留原文；所选源码、文档、测试与元数据未改动任何字符 | [上游原文/re2-2026-12-08](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/上游原文/README.md)（说明页；文件位于专题 `上游原文/re2-2026-12-08/`） | 共 90 个内容文件、990,674 字节、30,958 行：根目录与构建元数据 11 个（49,808 字节、1,559 行）；文档与基础工具 7 个（52,849 字节、1,305 行）；核心引擎源码 36 个（584,945 字节、18,552 行）；测试与验证辅助 28 个（244,281 字节、7,771 行）；Python 绑定 8 个（58,791 字节、1,771 行）。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：只取与模式解析（`parse.cc`、`regexp.h/cc`、`simplify.cc`）、语法树操作码与错误码、量词与字符类边界、UTF-8 编解码工具（`util/utf.h`、`util/rune.cc`、`util/strutil.*`）、编译与程序表示（`compile.cc`、`prog.h/cc`、`walker-inl.h`）、执行引擎（`nfa.cc`、`bitstate.cc`、`dfa.cc`、`onepass.cc`）、预过滤与多模式（`prefilter*`、`filtered_re2*`、`set.*`）、主接口与选项（`re2.h/cc`）、Unicode 表接口与生成脚本、测试与验证辅助、Python 包装与 pybind11 绑定、构建元数据、语法文档与许可直接相关的文件。未复制整仓、未检出 Git 历史与其它分支、未归档基准日志与平台外围资产。
- 原文按仓库相对路径原样存放于专题 `上游原文/re2-2026-12-08/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换；归档前后逐文件哈希与源克隆对象库一致，全部 90 个文件为 LF、无 CR，唯一不含末尾换行的是 `python/LICENSE`（10 字节），其余 89 个文件以 LF 结尾，全部小于 5 MB。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`2026-12-08` 是上游按日期命名的发布标签，标签为带独立对象的 annotated tag，解引用后指向提交 `bacc11854a14cb9dc628f95a489c611a15268431`，提交消息为 `re2: prepare to tag 2026-12-08 (#712)`；固定该提交后，专题中所有行号与机制描述均以其为准。归档保留 `BUILD.bazel`、`CMakeLists.txt`、`MODULE.bazel`、`Makefile`、`libre2.symbols`、`re2Config.cmake.in`、`runtests` 等构建元数据，但未安装或执行任何构建工具。
- 仓库规模说明：固定提交下仓库共 139 个跟踪文件、1,674,475 字节、49,427 行；本专题归档 90 个文件，其余 49 个路径仅登记未复制。归档中单文件最大为 `re2/parse.cc`（78,578 字节、2,529 行）。
- 许可注意：根目录 `LICENSE` 为 BSD 3-Clause 正文，已随 90 文件归档；`python/LICENSE` 为绑定目录独立文件，亦已归档。本专题仅引用许可文本、`README.md` 与 `SECURITY.md` 说明，未对许可文本作法律解释。本库自写 Markdown 按项目约定采用 MIT；归档文件、逐行节选与中文注释的再分发应自行核实 BSD 3-Clause 的版权与许可声明保留义务。
- 引用入口：[专题 README](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/README.md)、[机制与源码拆解](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/机制与源码拆解.md)、[检测映射](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/检测映射.md)、[拆解注释索引](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/拆解注释/README.md)、[上游原文 README](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库中未选的 49 个路径：生成数据表 `re2/unicode_groups.cc`、`re2/unicode_casefold.cc`、`re2/perl_groups.cc` 3 个；`re2/fuzzing/re2_fuzzer.cc`、`re2/testing/exhaustive1_test.cc`、`exhaustive2_test.cc`、`exhaustive3_test.cc`、`regexp_benchmark.cc` 5 个；`util/pcre.cc`、`util/pcre.h` 2 个；`app/` 9 个、`benchlog/` 6 个、`.github/` 9 个、`.bcr/` 3 个、`doc/mksyntaxgo/` 3 个；根目录 `.bazelrc`、`.gitignore`、`ucs2.diff`、`testinstall.cc`、`WORKSPACE.bazel`、`WORKSPACE.bzlmod`、`libre2.symbols.darwin`、`re2.pc.in` 8 个；`lib/git/commit-msg.hook` 1 个 | 标签 `2026-12-08` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦解析、编译、执行引擎、预过滤、API、Python 与测试文本；生成表体量大且由归档内脚本生成；穷举测试与基准不参与机制说明；CI、平台打包、日志与示例应用属于外围资产 | 主文与注释只在已归档调用点、头文件接口与生成脚本处描述；生成表的精确码点区间未逐项核对，依赖未归档表的属性组边界不能从归档文本独立验证；基准与模糊测试结果未引用 |
| 构建与开发工具链：Abseil、CMake、Bazel、g++/clang、gtest、benchmark、`pkg-config` 等（`BUILD.bazel`、`MODULE.bazel`、`CMakeLists.txt`、`Makefile` 声明或引用） | 未归档、未安装 | 属于第三方工具与开发环境，不在固定提交的源码树内；本专题不安装不运行 | 只读取 `BUILD.bazel`、`MODULE.bazel`、`CMakeLists.txt`、`Makefile`、`libre2.symbols` 的静态配置；未执行构建、测试或基准，工具版本、行为与许可文本未核对 |
| 第三方运行/编译依赖：Abseil 头文件与库（`absl::string_view`、`absl::log`、`absl::FixedArray`、`absl::InlinedVector`、`absl::call_once`、`absl::once_flag` 等）、pybind11（`python/_re2.cc`）、Python 3 运行时与标准库（`python/re2.py`、`python/re2_test.py`） | 未归档；接口仅见归档源码引用 | 属第三方库与语言运行时，不在上游仓库固定提交的对象树内；本专题不下载、不编译、不导入 | 主文与注释只按调用点、类型与接口声明描述交互；Abseil 内部实现、pybind11 异常转换与 GIL 细节、Python 版本差异未逐行核对；未取得这些第三方项目的许可文本 |
| Sigma/YARA/Suricata 检测规则与 SIEM 查询语言 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/检测映射.md) 第 6 节以“查询与验证方向草稿”列出思路，明确不是可部署规则、未执行验证 |
| 真实正则模式、真实输入文本、业务日志、宿主应用服务与网络数据 | 未取得、未固定 | 不属于固定源码提交；本专题不启动进程、不安装包、不访问网络、不接触真实模式或用户文本 | 只在解析错误、日志字段、引擎选择、预过滤契约与检测映射中描述静态可见线索；运行态、平台差异与真实数据流未核对 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `google/re2` 标签 `2026-12-08` 的提交 `bacc11854a14cb9dc628f95a489c611a15268431`。取得方式为在工作目录外执行浅克隆并核对标签类型与提交，只取固定提交文件，未检出历史与其它分支；取得日期 2026-12-22。核对时 `git cat-file -t 2026-12-08` 返回 `tag`，说明该标签是带独立对象的 annotated tag，`git rev-parse 2026-12-08` 返回标签对象 `6f8bafe83cf30e708f93e3acb6517fc1818df15b`，`git rev-parse "2026-12-08^{}"` 与 `git rev-parse HEAD` 返回解引用提交 `bacc11854a14cb9dc628f95a489c611a15268431`。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换。GitHub 直连在部分网络环境下可能需要固定解析地址或重试，但归档只依赖最终固定提交对象，不依赖网络内容的其它版本。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `re2-2026-12-08/BUILD.bazel`），每行以两个空格分隔 64 位小写十六进制 hash 与路径，按路径码点排序，UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行（9,080 字节），其自身 SHA-256 为 `e5ab5664b610664f259cba5267ba4adde58a9ca234e5827727673506a2b7756d`，首行为 `re2-2026-12-08/BUILD.bazel`，末行为 `re2-2026-12-08/util/utf.h`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致；全部 90 个文件为 LF、无 CR，唯一不含末尾换行的是 `python/LICENSE`（10 字节），其余 89 个文件以 LF 结尾，全部小于 5 MB。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、990,674 字节、30,958 行；单文件最大 `re2/parse.cc`（78,578 字节、2,529 行），全部小于 5 MB。分组为根目录与构建元数据 11 个 / 49,808 字节 / 1,559 行；文档与基础工具 7 个 / 52,849 字节 / 1,305 行；核心引擎源码 36 个 / 584,945 字节 / 18,552 行；测试与验证辅助 28 个 / 244,281 字节 / 7,771 行；Python 绑定 8 个 / 58,791 字节 / 1,771 行。逐文件明细见 [上游原文/README.md](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记为 0、代码围栏配对、机制主文汉字数（不含代码块 12,087 汉字）与二级章节数（16），五篇注释节选数（23、22、22、24、24，各篇在 15～28 处范围内，合计 115 处、覆盖 35 个文件），检测映射二级章节数（7）与 C1～C9 行为链、剥离代码块后的本地相对链接解析与存在性、以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果以发布前本地校验为准。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录（`sub_re2/` 与工作区临时脚本），不在知识库正文中建立链接。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 RE2、Abseil、CMake、Bazel、g++、clang、Python、pybind11、gtest、benchmark 或任何依赖、测试套件、诊断脚本、检测查询与本地服务；未导入 `re2` 模块。
- 未实际解析、化简、编译或匹配任何正则表达式，未运行任何 `Regexp::Parse`、`Simplify`、`Compiler`、DFA、NFA、BitState、OnePass、`RE2::Set`、`FilteredRE2`、`PrefilterTree`、`RE2::Match`、`Replace`、`GlobalReplace` 测试或回归；未构造任何恶意模式、极端文本或非法 UTF-8 输入，未复现任何错误码、日志或回退行为。
- 未执行 [检测映射](../../../Web安全/编码与解析/RE2正则引擎与线性时间匹配边界/检测映射.md) 中的任何查询方向、隔离验证设计或行为链观测；这些内容仅为静态设计草稿，不是可部署规则。
- 所有“默认值”“拒绝路径”“预算计算”“引擎选择”“回退阈值”“预过滤剪枝”“错误参数”结论均来自固定提交源码文本、仓库文档、测试文本与语法文档的静态阅读；运行时行为、依赖内部实现、日志实际输出与部署环境影响未实测，全部结论未执行、未实测。

## 五、已知缺口

- **未归档文件造成的缺口**：未选的 49 个路径未复制、未逐文件核对。其中 `re2/unicode_groups.cc`、`re2/unicode_casefold.cc`、`re2/perl_groups.cc` 是 `unicode_groups.h`、`unicode_casefold.h` 声明的实际表实现，未归档意味着 `\p{...}`、`[[:...:]]`、`\d`、`\w`、`\s`、大小写折叠与 `IsValidCaptureName` 所依赖的精确码点集合无法从归档文本独立验证；`re2/fuzzing/re2_fuzzer.cc`、`re2/testing/exhaustive1_test.cc` 至 `exhaustive3_test.cc`、`regexp_benchmark.cc` 与 `benchlog/` 未归档，模糊测试语料、穷举测试覆盖与性能数据未核对；`util/pcre.cc`、`util/pcre.h` 与 `app/` 未归档，PCRE 对照与示例应用未核对；`.github/`、`.bcr/`、`doc/mksyntaxgo/`、`benchlog/`、`libre2.symbols.darwin`、`re2.pc.in`、`WORKSPACE.bazel`、`WORKSPACE.bzlmod` 等外围配置未核对。
- **依赖与工具链缺口**：Abseil 的头文件与库实现（`absl::string_view`、日志、`FixedArray`、`InlinedVector`、`call_once` 与钩子机制）、pybind11 的异常转换与 GIL 处理、Python 3 的 `functools.lru_cache` 与 `str`/`bytes` 行为、CMake/Bazel/g++ 的实际构建结果均未读取或运行；`README.md` 与 `python/setup.py` 对构建环境的描述（如 Windows 上“probably fail”）只是上游文本，未在本机验证；第三方许可文本未复制。
- **源码层面的静态边界与差异（专题保留差异并以源码为准）**：
  - `parse.cc` 的 `maximum_repeat_count=1000` 只约束 `{n,m}`、`{n,}`、`{n}` 的显式数字，`*`、`+`、`?` 无计数上限；`RepetitionWalker` 在 `min>=2 || max>=2` 时检查叠加重复总数，注释称任何达到 2 倍以上的嵌套深度最多到 9 就会触发错误，但具体模式的拒绝结果未运行核对；`ParseInteger` 的 `n>=100000000` 溢出保护与拒绝前导零的行为只按源码文本描述。
  - `StringViewToRune` 显式检查 `chartorune` 返回的 `*r > Runemax`，并把“消耗 1 字节且结果为 `Runeerror`”判为 `kRegexpBadUTF8`；`compile.cc` 的 `Add_80_10ffff` 又故意允许 `E0`/`F0` 过长编码与 `F4` 超过 `10FFFF` 的码点以缩小字节码。这两处位于解析与编译的不同阶段，具体输入在匹配阶段的表现未实测，不能从静态文本断言所有非法 UTF-8 都会被拒绝或接受。
  - `Compiler::Compile` 的 `IsAnchorStart`/`IsAnchorEnd` 深度限制为 4 且只沿首/尾子节点与 Capture 穿透，源码注释承认会漏判 `(\Aa|\Ab)` 之类结构；`Finish` 的 `dfa_mem_` 计算先扣 `sizeof(Prog)`、指令数组与 `list_heads_`，`Flatten` 只在 `size_<=512` 时生成 `list_heads_`；`bit_state_text_max_size_ = 256*1024/list_count_ - 1` 的确切余量只按整数除法公式描述，未构造边界文本验证。
  - `DFA::InlinedSearchLoop` 的回退判断依赖 `dfa_should_bail_when_slow`、`resetp != NULL`、`(p-resetp) < 10*state_cache_.size()` 与 `kind_ != kManyMatch` 四个条件同时成立，注释给出的 0.2 MB/s 与 2 MB/s 基准只是源码注释；`CachedState` 的 `kStateCacheOverhead=18` 是估算值，`mem_budget_=-1` 的信号如何在不同调用路径转换为返回值只按控制流描述，未运行验证。
  - `IsOnePass` 最多从 `dfa_mem_` 借四分之一，节点数上限 `2+inst_count(kInstByteRange)` 且 `maxnodes>=65000` 或 `dfa_mem_/4/statesize < maxnodes` 即失败；`SearchOnePass` 只允许锚定或完整匹配，`kMaxCap=10` 对应 `kMaxOnePassCapture=5`；这些常量与静态断言一致，但具体模式是否被判为 one-pass 未运行核对。
  - `PrefilterTree` 的去重、`propagate_up_at_count` 计数与概率式剪枝只在静态文本中确认，剪枝只处理 `AND` 节点且 `parents.size()>9` 时可能删除边，源码未给出误差界；`FilteredRE2` 返回的原子串被注释声明为“小写且去重”，调用方若大小写敏感匹配可能漏报；`Set::Match` 在 `dfa_failed` 时只报告 `kOutOfMemory` 而不回退，`kInconsistent` 由 `matches->empty()` 触发，这些路径未运行验证。
  - `RE2::Match` 的小文本绕过 DFA 条件为 `can_one_pass && text.size() <= 4096 && (ncap > 1 || text.size() <= 16)` 或 `can_bit_state && text.size() <= bit_state_text_max_size && ncap > 1`，跳过时不记录 inconsistency 日志；未跳过但结果不一致时记录 `SearchOnePass/SearchBitState/SearchNFA inconsistency` 并返回 false。该差异为静态阅读结论，未通过构造输入复现。
  - `GlobalReplace` 的空匹配前进在 UTF-8 模式下用 `fullrune`/`chartorune` 解码一个字符，遇到 `>Runemax` 或解码错误退回 1 字节，Latin-1 路径直接 1 字节；Python 侧 `_match` 用 `CharLenToBytes(encoded_text, encoded_pos, 1)` 前进一个字符的 UTF-8 字节长度，而 `_re2.cc` 的 `OneCharLen` 只看前导字节并假设输入是有效 UTF-8。这两种前进策略对非法 UTF-8 的具体输出未实测。
  - `python/re2.py` 的 `@functools.lru_cache(typed=True)` 最多 128 项，每项底层默认 8 MiB，docstring 称最坏约 1 GiB；`Filter.Match(potential=True)` 与普通 `Match` 的差异、未 `Compile` 调用抛 `Match() called before compiling` 由测试文本佐证，但专题未导入模块或运行测试。
  - 归档内 `MODULE.bazel` 第 21 行、`doc/syntax.html` 第 2 行、`python/setup.py` 第 116 与 126 行、`re2/onepass.cc` 第 451 行、`re2/re2.cc` 第 961 行、`re2/testing/re2_test.cc` 第 6 行含上游自带的标记或注释词，本专题自写文档未引用这些词，节选区间均避开这些行；这不影响源码语义，但手工继续摘录时需注意。
- **版本差异缺口**：未检出 `2026-12-08` 之前的 Git 历史，无法通过源码 diff 比较版本差异；主文中的版本事实仅限当前快照，未核对更早或更晚标签是否改变了 `maximum_repeat_count`、预算公式、回退阈值或生成表内容。
- **许可与来源边界**：未复制 Abseil、pybind11、Python 或测试/基准工具的许可文本；BSD 3-Clause 正文与 `python/LICENSE` 仅按归档原文引用，未作法律解释。自写文档按项目约定采用 MIT，与上游源码混排引用时的许可合规解释需以实际发布方式复核。
