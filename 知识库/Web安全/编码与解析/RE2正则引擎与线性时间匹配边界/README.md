# RE2 正则引擎与线性时间匹配边界

本专题以 Google RE2 仓库（标签 `2026-12-08`，annotated tag 对象 `6f8bafe83cf30e708f93e3acb6517fc1818df15b`，解引用提交 `bacc11854a14cb9dc628f95a489c611a15268431`，提交日期 2026-12-07）为样本，拆解从模式文本进入解析器到匹配结果返回的完整机制链路：`ParseState` 手写栈与语法树节点、量词与字符类上限、UTF-8 解码与捕获名规则、`SimplifyWalker` 展开、`Compiler` 片段构造与 `PatchList`、`Prog` 指令位布局、`Optimize`/`Flatten` 布局、NFA 线程模拟、BitState 位图回溯、DFA 状态缓存与预算回退、OnePass 单遍匹配、`Prefilter`/`PrefilterTree`/`FilteredRE2`/`RE2::Set` 多模式接口、`RE2::Options` 与 `RE2::Match` 引擎选择、`Replace`/`GlobalReplace` 空匹配前进、Unicode 折叠与字符组表接口、Python 包装与 pybind11 绑定，以及测试与构建文本。重点不在于“如何调用 RE2 写一个匹配”，而在于“不可信模式与不可信输入进入这层层机关时，哪些限制由语法规则提供，哪些由字节码近似、内存预算、引擎回退或调用方契约承担，哪些观测点只能通过日志、错误码或外部埋点获得”。

内容全部来自公开仓库固定提交的源码、文档、测试与构建文本的静态阅读和文本分析。没有安装、编译、启动或执行 RE2、Abseil、CMake、Bazel、Python、pybind11 或任何依赖；没有运行任何解析、化简、编译、DFA 构建、匹配、替换或测试；没有启动任何服务、脚本、隔离验证环境或网络探测。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、解析与语法树、解析上限/字符类/UTF-8、构造与化简、编译到 Prog 与指令模型、预算/布局/锚点近似、NFA、BitState、DFA、OnePass、预过滤与多模式、RE2 API/选项/替换/错误、Unicode 编码与字表边界、Python 绑定/构建/测试、检测衔接与已知缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-正则解析语法树与化简注释.md](拆解注释/01-正则解析语法树与化简注释.md) | 解析器栈与伪操作、`maximum_repeat_count`、计数后缀解析、UTF-8 解码、字符类与捕获名、环视拒绝、`SimplifyRepeat`、`ConcatOrAlternate`、`RequiredPrefix`/`RequiredPrefixForAccel`（23 处节选） |
| [拆解注释/02-编译指令布局与预算注释.md](拆解注释/02-编译指令布局与预算注释.md) | `PatchList`/`Frag`、`AllocInst`、`Cat`/`Alt`/`Plus`/`Star`/`Quest`、基础指令、UTF-8 字节范围与 `80-10FFFF` 放宽、`Inst` 位布局、`Optimize`/`EmptyFlags`/`Flatten`、`Setup`/`Compile`/`Finish`/`CompileSet`（22 处节选） |
| [拆解注释/03-NFA位图DFA与OnePass引擎注释.md](拆解注释/03-NFA位图DFA与OnePass引擎注释.md) | NFA 线程队列、线程添加与两套匹配策略、BitState 位图与线性声明、DFA 构造预算与缓存、DFA 回退判断、`GetDFA` 预算切分、`SearchDFA`、OnePass 定义/位域/冲突检测/预算借用（22 处节选） |
| [拆解注释/04-预过滤集合与RE2接口注释.md](拆解注释/04-预过滤集合与RE2接口注释.md) | `Prefilter` 运算、`PrefilterTree` 去重与概率剪枝、`RegexpsGivenStrings`、`FilteredRE2` 契约与匹配、`RE2::Set` 错误模型与 `HaveMatch`、`Options` 文档与 `ParseFlags`、`Init`/`ReverseProg`、`Replace`/`GlobalReplace`、`RE2::Match` 全程（24 处节选） |
| [拆解注释/05-Unicode绑定测试与构建注释.md](拆解注释/05-Unicode绑定测试与构建注释.md) | UTF-8 编解码、折叠表与字符组表接口、Python 模块缓存与异常、`_re2` 偏移换算与 GIL、`Set`/`Filter` 测试、`setup.py` 构建条件、README 安全定位、语法计数限制、解析拒绝矩阵与 `NoCrash`、Makefile 的 C++17 检测、BSD 许可（24 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `2026-12-08`、标签对象与提交、BSD 许可、选取与排除范围、5 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `re2-2026-12-08/BUILD.bazel`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/RE2正则引擎与线性时间匹配边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为标签 `2026-12-08` 解引用的提交 `bacc11854a14cb9dc628f95a489c611a15268431`（标签对象 `6f8bafe83cf30e708f93e3acb6517fc1818df15b`，提交日期 2026-12-07T19:57:59-08:00，提交消息 `re2: prepare to tag 2026-12-08 (#712)`，取得日期 2026-12-22）；根目录 `LICENSE` 为 BSD 3-Clause（27 行、1,558 字节）；固定提交下仓库共 139 个文件、1,674,475 字节、49,427 行，专题归档 90 个、仅登记未复制 49 个；归档 90 个文件共 990,674 字节、30,958 行，单文件最大 `re2/parse.cc`（78,578 字节、2,529 行）；整体链路为 `Regexp::Parse` → `Regexp::Simplify` → `Compiler` → `Prog` → DFA/OnePass/BitState/NFA，另有 `RE2::Set` 与 `FilteredRE2`/`PrefilterTree` 两条多模式支路。
2. 读第 3～5 章，对照 [01 注释](拆解注释/01-正则解析语法树与化简注释.md)：`ParseState` 用 `Regexp*` 链栈与 `kLeftParen`/`kVerticalBar` 伪操作处理嵌套，入口在 `Latin1` 时先转 UTF-8，`Literal` 模式走字面量专用循环；`maximum_repeat_count=1000` 只约束计数重复，`PushRepetition` 还要用 `RepetitionWalker` 检查叠加总数；`ParseInteger` 拒绝前导零并在 `n>=100000000` 时返回 false，`MaybeParseRepetition` 失败不改写字符串视图；`StringViewToRune` 对 `chartorune` 的超范围结果做兜底并把非法编码报为 `kRegexpBadUTF8`；字符类解析对未转义 `-`、取反类换行、缺 `]` 都有独立错误码；`PushRegexp` 把单字符类化简为字面量，`SimplifyRepeat` 把 `x{n,m}` 展开为嵌套问号，`ConcatOrAlternate` 用两级树承载超过 65535 个子节点，`RequiredPrefix` 与 `RequiredPrefixForAccel` 分别服务于前缀剥离和加速。
3. 读第 6～7 章，对照 [02 注释](拆解注释/02-编译指令布局与预算注释.md)：`PatchList` 用指令字段保存补丁链，`AllocInst` 超过 `max_ninst_` 即置失败，`Star` 对可空子表达式改写成 `Quest(Plus(a))`；`AddRuneRangeUTF8` 按 UTF-8 字节长度拆分并在 `80-10FFFF` 特例中故意允许过长编码与超范围码点以缩小字节码；`Inst` 把 28 位 `out`、`last` 位与 3 位操作码压进 32 位，`kMaxInst=(1<<28)-1`；`Optimize` 消除 Nop 并把字节回环加匹配改写为 `kInstAltMatch`，`Flatten` 生成列表布局且只在 `size_<=512` 时生成 `list_heads_`；`Setup` 把 `max_ninst_` 截到 `1<<24` 与 `kMaxInst`，`Finish` 按 `max_mem` 扣除程序与列表内存得到 `dfa_mem_`，`CompileSet` 用 `"hello, world"` 做 DFA 探针。
4. 读第 8～11 章，对照 [03 注释](拆解注释/03-NFA位图DFA与OnePass引擎注释.md)：NFA 用 `SparseArray<Thread*>` 队列与显式栈，`Step` 在左最长与左偏模式间切换，`AltMatch` 在队首可短路；BitState 用 `list_count×(text.size()+1)` 位图记录 `(列表,位置)`，`Push` 对连续同 id 任务做游程合并，非锚定循环不清空位图以保持线性；DFA 构造先扣 `sizeof(DFA)`、队列、栈并要求至少 20 个状态空间，`CachedState` 按 18 字节缓存开销检查预算，额度耗尽返回 `NULL` 并触发 `ResetCache`，当平均每状态前进不足 10 字节且不是 `kManyMatch` 时回退 NFA；OnePass 只在锚定或完整匹配下可用，最多借 DFA 预算四分之一、节点上限 65000，出现字节冲突即失败。
5. 读第 12～13 章，对照 [04 注释](拆解注释/04-预过滤集合与RE2接口注释.md)：`Prefilter` 把连接中的精确串按长度乘积 16 截断，`PrefilterTree` 合并共享原子、对 `AND` 节点按父边数量 9 做概率剪枝，`RegexpsGivenStrings` 未编译且非空时把全部正则放入输出；`FilteredRE2` 不内置字符串匹配引擎，要求调用方按不区分大小写方式匹配小写原子，`AllPotentials` 只过滤不验证；`RE2::Set::Add` 把 `HaveMatch(n)` 拼到模式末尾，`Compile` 按模式文本排序后调用 `CompileSet`，`Match` 以 `kAnchored + kManyMatch` 调 DFA 并把失败归为 `kOutOfMemory`；`Options` 默认 `8<<20` 预算、`ClassNL` 恒在、非 POSIX 加 `LikePerl`；`Match` 先查强制前缀，再按锚定、小文本条件和 `can_one_pass`/`can_bit_state` 选择引擎，DFA 失败时输出含四个字段的 `DFA out of memory:` 并回退，未跳过 DFA 时对不一致结果写 inconsistency 日志。
6. 读第 14 章：`util/utf.h` 固定 `Rune`、`UTFmax=4`、`Runeerror=0xFFFD`、`Runemax=0x10FFFF`；`chartorune` 拒绝过长编码并在非法时消耗 1 字节返回 `Runeerror`，`runetochar` 把超范围码点折为 `Runeerror`；`unicode_casefold.h` 说明分组折叠表从 2049 对约 16 kB 压到 274 项约 3 kB，`unicode_groups.h` 声明三张字符组表；但 `unicode_groups.cc`、`unicode_casefold.cc`、`perl_groups.cc` 未归档，只能核对接口与生成脚本，不能从归档验证具体码点；`README.md` 明确不做 Unicode 归一化，`\b`/`\B` 只按 ASCII 单词字符判断。
7. 读第 15 章与 [05 注释](拆解注释/05-Unicode绑定测试与构建注释.md)：Python 包装用 `@lru_cache(typed=True)` 缓存最多 128 个 `_Regexp`，缓存键为模式加 13 项选项值，默认每对象 8 MiB 因此最坏约 1 GiB；`str` 加 Latin-1 抛 `re2.error`，`_match` 用 `CharLenToBytes`/`BytesToCharLen` 做线性偏移换算，空匹配前进一个字符；`_re2.cc` 在 `Match` 期间释放 GIL，失败时清空 groups 并返回 `(-1,-1)` span；`Filter.potential=True` 返回潜在集合而普通 `Match` 做实际正则验证；`setup.py`、`Makefile`、`CMakeLists.txt` 要求系统 RE2、pybind11 与 C++17；`parse_test.cc` 的 `InvalidRegexps` 与 `re2_test.cc` 的 `NoCrash`、`ErrorCodeAndArg` 固定了语法拒绝与错误参数期望，全部只读未运行。
8. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态依据/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma、YARA、Suricata 或 SIEM 规则；第 7 节的隔离验证设计未执行。需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/RE2正则引擎与线性时间匹配边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `google/re2` 标签 `2026-12-08`（annotated tag 对象 `6f8bafe83cf30e708f93e3acb6517fc1818df15b`，解引用提交 `bacc11854a14cb9dc628f95a489c611a15268431`，提交日期 2026-12-07）的 90 个选定文件（根目录与构建元数据 11 个；文档与基础工具 7 个；核心引擎源码 36 个；测试与验证辅助 28 个；Python 绑定 8 个），共 990,674 字节、30,958 行，单文件最大 `re2/parse.cc`（78,578 字节、2,529 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,080 字节，SHA-256 为 `e5ab5664b610664f259cba5267ba4adde58a9ca234e5827727673506a2b7756d`）。行号均相对 `上游原文/re2-2026-12-08/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节，12,087 汉字不含代码块）、五篇逐段注释（共 115 处上游原文精确节选，覆盖 35 个文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有解析、化简、编译、NFA/BitState/DFA/OnePass 执行、预过滤、替换与 Python 绑定语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 RE2 及其依赖（Abseil、CMake、Bazel、Python、pybind11、测试与基准工具），未执行任何解析、编译、匹配、替换、构建、测试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象）。
- 已知缺口：未选的 49 个路径（生成数据表 `re2/unicode_groups.cc`、`re2/unicode_casefold.cc`、`re2/perl_groups.cc`；`re2/fuzzing/re2_fuzzer.cc`；`util/pcre.cc`、`util/pcre.h`；`app/` 9 个；`benchlog/` 6 个；`.github/` 9 个；`.bcr/` 3 个；`doc/mksyntaxgo/` 3 个；`re2/testing/exhaustive1_test.cc`、`exhaustive2_test.cc`、`exhaustive3_test.cc`、`regexp_benchmark.cc`；`testinstall.cc`；`WORKSPACE.bazel`、`WORKSPACE.bzlmod`；`libre2.symbols.darwin`；`re2.pc.in`；`ucs2.diff`；`.bazelrc`；`.gitignore`；`lib/git/commit-msg.hook`）未归档或未逐文件核对；字符组与折叠表的精确码点集合因此不能从归档文本独立验证；`MODULE.bazel` L21、`doc/syntax.html` L2、`python/setup.py` L116/L126、`re2/onepass.cc` L451、`re2/re2.cc` L961、`re2/testing/re2_test.cc` L6 含上游自带标记词，已避开节选与引用；上游历史版本未做 diff，版本判断仅限当前快照。详见[机制与源码拆解.md](机制与源码拆解.md) 第 14、16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/RE2正则引擎与线性时间匹配边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/google/re2>，标签 `2026-12-08`（annotated tag 对象 `6f8bafe83cf30e708f93e3acb6517fc1818df15b`，解引用提交 `bacc11854a14cb9dc628f95a489c611a15268431`，提交作者 Russ Cox，提交日期 `2026-12-07T19:57:59-08:00`，提交消息 `re2: prepare to tag 2026-12-08 (#712)`），取得日期 2026-12-22。根目录 `LICENSE` 为 BSD 3-Clause 许可正文（27 行、1,558 字节，含 `Copyright (c) 2009 The RE2 Authors. All rights reserved.`、再分发与免责条款）；`README.md` 声明安全为首要目标并说明不支持回溯引用、环视断言与 Unicode 归一化；`SECURITY.md` 说明漏洞报告入口为 `https://g.co/vulnz` 并承诺 5 个工作日内响应。归档同时保留 `BUILD.bazel`、`CMakeLists.txt`、`MODULE.bazel`、`Makefile`、`libre2.symbols`、`re2Config.cmake.in`、`doc/syntax.txt`、`doc/syntax.html`、`python/setup.py`、`python/LICENSE`、`python/README` 等元数据。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/re2-2026-12-08/` 共 90 个文件、990,674 字节、30,958 行，单文件最大 `re2/parse.cc`（78,578 字节、2,529 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR，唯一不含末尾换行的是 `python/LICENSE`（10 字节），其余 89 个文件以 LF 结尾。
- 仅登记未复制：49 个未选路径（生成数据表 3 个、模糊测试与基准 5 个、PCRE 工具 2 个、平台与 CI 资产、历史测试与打包配置等）、构建与测试工具链（Abseil、CMake、Bazel、Compiler、gtest、benchmark、pybind11 等）与第三方运行环境（Python 3、C++ 标准库、操作系统平台差异）；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/RE2正则引擎与线性时间匹配边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 BSD 3-Clause 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/RE2正则引擎与线性时间匹配边界.md)。

## 相邻目录

- 上级导航：[编码与解析](../README.md)、[Web安全](../../README.md)
- 相邻专题：[PyYAML 解析与标签构造边界](../PyYAML解析与标签构造边界/README.md)（同属解析与构造边界，可与正则模式解析、字符类与编码转换对照）
- 相邻专题：[Jinja 模板渲染与沙箱边界](../../模板与反序列化/Jinja模板渲染与沙箱边界/README.md)（模板渲染与沙箱边界，可与 RE2 解析拒绝与内存预算对照）
- 相邻专题：[XSS 输出编码速查](../../XSS与输出编码/XSS输出编码速查/README.md)（输出编码边界，可与 RE2 的 UTF-8 编码与错误文本输出对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
