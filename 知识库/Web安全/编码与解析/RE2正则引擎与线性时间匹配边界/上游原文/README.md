# 上游原文说明：RE2 2026-12-08

本目录保存从 `google/re2` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 RE2、Abseil、CMake、Bazel、Python、pybind11 或其任何依赖，未运行任何解析、匹配、构建或测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/google/re2>
- 标签：`2026-12-08`（annotated tag）
- 标签对象：`6f8bafe83cf30e708f93e3acb6517fc1818df15b`
- 解引用提交：`bacc11854a14cb9dc628f95a489c611a15268431`
- 提交作者：Russ Cox
- 作者与提交时间：`2026-12-07T19:57:59-08:00`
- 提交消息：`re2: prepare to tag 2026-12-08 (#712)`
- 取得与归档日期：2026-12-22
- 许可：根目录 `LICENSE` 为 BSD 3-Clause（27 行、1,558 字节，`Copyright (c) 2009 The RE2 Authors. All rights reserved.`）；`python/LICENSE` 为 Python 绑定目录的独立许可文件（10 字节、1 行，上游原文件不以换行结尾）；`README.md`、`SECURITY.md`、`CONTRIBUTING.md` 保留上游原文，未改动任何字符。

固定提交下仓库共 139 个跟踪文件、1,674,475 字节、49,427 行。本目录归档其中 90 个文件，共 990,674 字节、30,958 行；其余 49 个路径仅登记未复制，范围见下一节。

## 选取与排除

选取原则是保留“模式解析 → 化简 → 编译 → Prog 布局 → NFA/BitState/DFA/OnePass 执行 → 预过滤与多模式接口 → Python 包装 → 构建与测试文本”链条上可直接引用的源码、头文件、文档、测试与元数据；同一目录下体量很大的生成表、穷举测试、基准、模糊测试器与平台外围资产不复制，仅登记路径。

未归档的 49 个路径包括：`.bcr/` 下 3 个、`.github/` 下 9 个、`benchlog/` 下 6 个、`app/` 下 9 个、`doc/mksyntaxgo/` 下 3 个；根目录 `.bazelrc`、`.gitignore`、`ucs2.diff`、`testinstall.cc`、`WORKSPACE.bazel`、`WORKSPACE.bzlmod`、`libre2.symbols.darwin`、`re2.pc.in`；`lib/git/commit-msg.hook`；`re2/fuzzing/re2_fuzzer.cc`；生成数据表 `re2/unicode_groups.cc`、`re2/unicode_casefold.cc`、`re2/perl_groups.cc`；`util/pcre.cc`、`util/pcre.h`；`re2/testing/exhaustive1_test.cc`、`exhaustive2_test.cc`、`exhaustive3_test.cc`、`regexp_benchmark.cc`。其中生成数据表由归档内的 `re2/make_unicode_groups.py`、`re2/make_unicode_casefold.py`、`re2/make_perl_groups.pl` 生成，本目录保留脚本与 `unicode_groups.h`、`unicode_casefold.h` 接口声明，但未复制三张 `.cc` 表，因此无法从归档文本逐项核对具体 Unicode 码点区间；这一点在 [机制与源码拆解](../机制与源码拆解.md) 第 14、16 章与 [来源说明](../../../../参考资料/来源说明/红队与对抗/RE2正则引擎与线性时间匹配边界.md) 中均有说明。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |

| 根目录与构建元数据 | 11 | 49808 | 1559 |
| 文档与基础工具 | 7 | 52849 | 1305 |
| 核心引擎源码 | 36 | 584945 | 18552 |
| 测试与验证辅助 | 28 | 244281 | 7771 |
| Python 绑定 | 8 | 58791 | 1771 |
| 合计 | 90 | 990674 | 30958 |

五个分组合计 90 个文件、990,674 字节、30,958 行；单文件最大 `re2/parse.cc`（78,578 字节、2,529 行），全部小于 5 MB。归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件；全部为 LF 换行、无 CR，唯一不含末尾换行的是 `python/LICENSE`（10 字节），其余 89 个文件以 LF 结尾。归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,080 字节，自身 SHA-256 为 `e5ab5664b610664f259cba5267ba4adde58a9ca234e5827727673506a2b7756d`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `re2-2026-12-08/BUILD.bazel`；首行为 `re2-2026-12-08/BUILD.bazel`，末行为 `re2-2026-12-08/util/utf.h`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `re2-2026-12-08/`）、字节数与行数；行数按 `splitlines()` 口径统计，`python/LICENSE` 不含换行计 1 行。


### 根目录与构建元数据（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `BUILD.bazel` | 12011 | 463 |
| `CMakeLists.txt` | 8888 | 283 |
| `CONTRIBUTING.md` | 79 | 1 |
| `LICENSE` | 1558 | 27 |
| `MODULE.bazel` | 1227 | 29 |
| `Makefile` | 12897 | 418 |
| `README.md` | 11420 | 259 |
| `SECURITY.md` | 293 | 4 |
| `libre2.symbols` | 258 | 16 |
| `re2Config.cmake.in` | 531 | 26 |
| `runtests` | 646 | 33 |

### 文档与基础工具（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `doc/syntax.html` | 32840 | 477 |
| `doc/syntax.txt` | 11917 | 463 |
| `util/malloc_counter.h` | 505 | 19 |
| `util/rune.cc` | 4941 | 260 |
| `util/strutil.cc` | 791 | 26 |
| `util/strutil.h` | 339 | 16 |
| `util/utf.h` | 1516 | 44 |

### 核心引擎源码（36 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `re2/bitmap256.cc` | 1001 | 43 |
| `re2/bitmap256.h` | 1911 | 88 |
| `re2/bitstate.cc` | 11905 | 389 |
| `re2/compile.cc` | 38927 | 1265 |
| `re2/dfa.cc` | 75170 | 2135 |
| `re2/filtered_re2.cc` | 3987 | 138 |
| `re2/filtered_re2.h` | 4281 | 115 |
| `re2/make_perl_groups.pl` | 2448 | 116 |
| `re2/make_unicode_casefold.py` | 3741 | 151 |
| `re2/make_unicode_groups.py` | 3033 | 117 |
| `re2/mimics_pcre.cc` | 6319 | 196 |
| `re2/nfa.cc` | 21063 | 714 |
| `re2/onepass.cc` | 23078 | 623 |
| `re2/parse.cc` | 78578 | 2529 |
| `re2/pod_array.h` | 1052 | 55 |
| `re2/prefilter.cc` | 17725 | 711 |
| `re2/prefilter.h` | 4929 | 168 |
| `re2/prefilter_tree.cc` | 11920 | 376 |
| `re2/prefilter_tree.h` | 5543 | 153 |
| `re2/prog.cc` | 37837 | 1181 |
| `re2/prog.h` | 19630 | 493 |
| `re2/re2.cc` | 40207 | 1355 |
| `re2/re2.h` | 42153 | 1074 |
| `re2/regexp.cc` | 27287 | 1004 |
| `re2/regexp.h` | 24342 | 693 |
| `re2/set.cc` | 5082 | 185 |
| `re2/set.h` | 2693 | 91 |
| `re2/simplify.cc` | 21084 | 689 |
| `re2/sparse_array.h` | 11976 | 394 |
| `re2/sparse_set.h` | 7142 | 266 |
| `re2/stringpiece.h` | 504 | 18 |
| `re2/tostring.cc` | 8746 | 351 |
| `re2/unicode.py` | 7746 | 284 |
| `re2/unicode_casefold.h` | 2539 | 77 |
| `re2/unicode_groups.h` | 1525 | 66 |
| `re2/walker-inl.h` | 7841 | 249 |

### 测试与验证辅助（28 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `re2/testing/backtrack.cc` | 9372 | 274 |
| `re2/testing/charclass_test.cc` | 5959 | 228 |
| `re2/testing/compile_test.cc` | 12018 | 431 |
| `re2/testing/dfa_test.cc` | 12455 | 376 |
| `re2/testing/dump.cc` | 4491 | 172 |
| `re2/testing/exhaustive_test.cc` | 932 | 35 |
| `re2/testing/exhaustive_tester.cc` | 6117 | 204 |
| `re2/testing/exhaustive_tester.h` | 3700 | 105 |
| `re2/testing/filtered_re2_test.cc` | 10363 | 343 |
| `re2/testing/mimics_pcre_test.cc` | 2087 | 79 |
| `re2/testing/null_walker.cc` | 1415 | 48 |
| `re2/testing/parse_test.cc` | 21845 | 586 |
| `re2/testing/possible_match_test.cc` | 9914 | 251 |
| `re2/testing/random_test.cc` | 3722 | 102 |
| `re2/testing/re2_arg_test.cc` | 6442 | 182 |
| `re2/testing/re2_test.cc` | 55196 | 1699 |
| `re2/testing/regexp_generator.cc` | 8757 | 284 |
| `re2/testing/regexp_generator.h` | 2693 | 77 |
| `re2/testing/regexp_test.cc` | 2314 | 87 |
| `re2/testing/required_prefix_test.cc` | 6072 | 201 |
| `re2/testing/search_test.cc` | 8806 | 338 |
| `re2/testing/set_test.cc` | 6226 | 235 |
| `re2/testing/simplify_test.cc` | 9164 | 289 |
| `re2/testing/string_generator.cc` | 3760 | 144 |
| `re2/testing/string_generator.h` | 2770 | 76 |
| `re2/testing/string_generator_test.cc` | 2719 | 114 |
| `re2/testing/tester.cc` | 20898 | 690 |
| `re2/testing/tester.h` | 4074 | 121 |

### Python 绑定（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `python/BUILD.bazel` | 1738 | 80 |
| `python/LICENSE` | 10 | 1 |
| `python/README` | 72 | 1 |
| `python/_re2.cc` | 11828 | 352 |
| `python/re2.py` | 17671 | 583 |
| `python/re2_test.py` | 19325 | 495 |
| `python/setup.py` | 5730 | 159 |
| `python/toolchains/generate.py` | 2417 | 100 |

<!-- kb-navigation:start -->

- [re2-2026-12-08/](re2-2026-12-08/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
