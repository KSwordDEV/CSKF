# 上游原文说明：simdjson v5.5.0

本目录保存从 `simdjson/simdjson` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 simdjson、CMake、编译器、测试、模糊器或任何依赖，未运行任何解析、校验、最小化、释注、构建或测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/simdjson/simdjson>
- 标签：`v5.5.0`（annotated tag，`git cat-file -t refs/tags/v5.5.0` 返回 `tag`）
- 标签对象：`5944e49b46fcad12cb6ca4d12d632263992e95d0`
- 标签者：`github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>`
- 标签时间：时间戳 `1797777981 +0000`（`2026-12-20T14:46:21+00:00`）
- 标签消息：`version 5.5.0`
- 解引用提交：`a4d43ea3620344f64e058a896ed9c9237f57d924`
- 提交作者与提交者：`github-actions[bot]`
- 作者与提交时间：`2026-12-20T14:46:21 +0000`（`2026-12-20T14:46:21Z`）
- 提交主题：`5.5.0`
- 取得与归档日期：2026-12-22
- 版本头：`include/simdjson/simdjson_version.h` 声明 `SIMDJSON_VERSION "5.5.0"` 与主次修订号 5、5、0
- 许可：根目录 `LICENSE` 为 Apache License 2.0 全文（201 行、11,355 字节）；`LICENSE-MIT` 为 MIT 许可（18 行、1,065 字节，含 `Copyright 2018-2025 The simdjson authors`）；`README.md` 明确说明使用者可在两份许可中任选其一，并列出随源码打包的第三方许可：`windows/dirent_portable.h` 为 MIT，string-view 库为 Boost 许可，数字序列化使用的 Żmij 移植为 MIT 或 Boost 1.0，运行时派发使用了 PyTorch 的 3-clause BSD 代码，`src/internal/isadetection.h` 开头保留相应 BSD 3-Clause 版权正文，`src/icelake.cpp` 的 AVX-512 UTF-8 检查器注释标明改编自 MIT 许可的 ffutf，`include/simdjson/internal/fast_float.h` 头注释声明其为 fast_float v8.2.10 并按 Apache-2.0 或 MIT 或 BSL-1.0 提供。除 `LICENSE`、`LICENSE-MIT` 与头注释外，这些第三方组件的独立许可文本未作为独立文件归档。

固定提交下仓库对象树共 836 个文件，其中 26 个文件包含 CR，0 个空文件，2 个文件不小于 5 MB（位于生成物 `singleheader/` 目录），筛选后的合规候选为 808 个。本目录归档其中 90 个文件，共 2,340,029 字节、55,368 行；其余 746 个路径仅登记未复制，范围见下一节。

## 选取与排除

选取原则是保留“入口与常量 → 错误模型与实现抽象 → Stage 1 结构索引、扫描器与 UTF-8 → Stage 2 磁带、字符串与数字 → DOM 与文档流 → On-Demand 状态机、深度边界与查询 → 后端实现与分派 → 测试与模糊测试文本 → 设计文档与构建元数据”链条上可直接引用的源码、头文件、测试、文档与元数据；同一目录下体量很大的合并单文件、生成表外围、CI 资产、图片、基准数据以及未选后端不复制，仅登记路径。

未归档的 746 个路径主要包括：`singleheader/`（含两个不小于 5 MB 的合并头文件及其生成过程与脚本）；`src/internal/error_tables.cpp`、`src/to_chars.cpp`、`src/from_chars.cpp`、`src/internal/simdprune_tables.cpp`；未选的后端 `src/ppc64.cpp`、`src/lasx.cpp`、`src/rvv-vls.cpp`；`include/simdjson/generic/ondemand/` 下未选的 `document_stream.h`/`document_stream-inl.h`、`logger.h`/`logger-inl.h`、`token_iterator.h`/`token_iterator-inl.h`、`field.h`/`field-inl.h`、`json_type.h`/`json_type-inl.h`、`base.h`、`deserialize.h`、`serialization.h`/`serialization-inl.h`、`std_deserialize.h`、`ranges.h`/`ranges-inl.h`、`json_path` 实现等；`include/simdjson/dom/` 下未选的 `base.h`、`serialization.h`/`serialization-inl.h`、`array.h`、`object.h`、`element.h`/`element-inl.h`、`parser.h` 之外的部分 DOM 头；`include/simdjson/internal/` 下未选的 `dom_parser_implementation.h`、`tape_ref.h`/`tape_ref-inl.h`、`tape_type.h`、`atomic_ptr.h`、`instruction_set.h`；`padded_string_view.h`/`padded_string_view-inl.h`、`buffer_allocator.h`、`compiler_check.h`、`portability.h`、`concepts.h`、`constevalutil.h`、`dom.h`、`ondemand.h`、`builder.h`、`convert.h`、`compile_time_json.h`；`tests/` 下其余测试与辅助头、`fuzz/` 其余语料、`doc/` 其余文档与图片、`cmake/` 其余脚本、`.github/`、`images/`、`benchmark/`、`tools/` 与根目录 `Makefile`、`Dockerfile`、`amalgamate*` 等。其中 `logger.h` 与 `error_tables.cpp` 未归档意味着库内错误日志是否输出与错误消息全文不能从归档确认；`singleheader/` 未归档意味着单文件分发形态未核对；未选后端与 On-Demand 其余头文件未归档意味着对应平台的 ISA 检测、`document_stream` 与部分查询实现只能在已归档调用点与测试文本中间接描述。相关缺口在 [机制与源码拆解](../机制与源码拆解.md) 第 16 章与[来源说明](../../../../参考资料/来源说明/红队与对抗/simdjson解析与深度边界.md)中均有说明。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与构建元数据 | 8 | 64405 | 1418 |
| 公共头、错误模型与实现选择 | 9 | 65389 | 1818 |
| Stage 1 结构索引、UTF-8 与扫描器 | 11 | 101283 | 2400 |
| Stage 2 磁带构建与数字字符基础 | 11 | 403164 | 10038 |
| DOM、输入填充与文档流接口 | 12 | 189640 | 4898 |
| On-Demand 状态机与查询接口 | 14 | 538791 | 11621 |
| 后端实现与实现分派 | 9 | 89719 | 2409 |
| 测试与模糊测试文本 | 12 | 547662 | 13763 |
| 设计文档 | 4 | 339976 | 7003 |
| 合计 | 90 | 2340029 | 55368 |

九个分组合计 90 个文件、2,340,029 字节、55,368 行；单文件最大 `doc/basics.md`（225,348 字节、4,707 行），全部小于 5 MB。归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件；全部为 LF 换行、无 CR；其中 76 个以 LF 结尾，以下 14 个文件原始字节没有末尾换行：`include/simdjson/generic/jsoncharutils.h`、`include/simdjson/generic/ondemand/raw_json_string.h`、`include/simdjson/generic/ondemand/value_iterator.h`、`include/simdjson/minify.h`、`src/generic/stage1/buf_block_reader.h`、`src/generic/stage1/json_escape_scanner.h`、`src/generic/stage1/json_minifier.h`、`src/generic/stage1/utf8_validator.h`、`src/generic/stage2/stringparsing.h`、`src/generic/stage2/tape_writer.h`、`src/haswell.cpp`、`src/internal/jsoncharutils_tables.cpp`、`src/internal/numberparsing_tables.cpp`、`src/westmere.cpp`。这些文件保留了原始字节，没有补齐换行，归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、10,336 字节，自身 SHA-256 为 `bee315d62691c61a0cf832c1597d184a421a284887845ad947df08e029d3167f`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `simdjson-v5.5.0/CMakeLists.txt`；首行为 `simdjson-v5.5.0/CMakeLists.txt`，末行为 `simdjson-v5.5.0/tests/ondemand/ondemand_validate_tests.cpp`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 标记词与禁用语汇说明

归档文件中有 7 个文件、共 9 处含上游自带的标记或注释词，属于本专题自写文档的禁用语汇；这些位置分别是 `CMakeLists.txt` 第 255、259 行，`cmake/implementation-flags.cmake` 第 56 行，`src/icelake.cpp` 第 205 行，`src/generic/stage2/tape_builder.h` 第 453 行，`include/simdjson/dom/document_stream-inl.h` 第 453 行，`include/simdjson/generic/ondemand/array.h` 第 293 行，`include/simdjson/generic/ondemand/object.h` 第 613、668 行。五篇注释的节选区间均已避开这些行，自写文档中也未引用原词；归档原文本身保持原样，未改动任何字符。若后续手工继续摘录这些文件，需要继续避开相应行。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `simdjson-v5.5.0/`）、字节数与行数；行数按 `splitlines()` 口径统计，14 个无末尾换行的文件按原始字节计行，未补齐换行。

### 根目录、许可与构建元数据（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 11355 | 201 |
| `LICENSE-MIT` | 1065 | 18 |
| `README.md` | 17306 | 312 |
| `SECURITY.md` | 190 | 7 |
| `CONTRIBUTING.md` | 7953 | 112 |
| `CMakeLists.txt` | 22630 | 648 |
| `simdjson.pc.in` | 305 | 11 |
| `cmake/implementation-flags.cmake` | 3601 | 109 |

### 公共头、错误模型与实现选择（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `include/simdjson.h` | 2088 | 65 |
| `include/simdjson/simdjson.h` | 267 | 11 |
| `include/simdjson/simdjson_version.h` | 703 | 26 |
| `include/simdjson/base.h` | 5225 | 141 |
| `include/simdjson/common_defs.h` | 16577 | 428 |
| `include/simdjson/error.h` | 17911 | 487 |
| `include/simdjson/error-inl.h` | 7629 | 239 |
| `include/simdjson/implementation.h` | 8297 | 244 |
| `include/simdjson/implementation_detection.h` | 6692 | 177 |

### Stage 1 结构索引、UTF-8 与扫描器（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/generic/stage1/json_structural_indexer.h` | 25276 | 521 |
| `src/generic/stage1/utf8_lookup4_algorithm.h` | 9540 | 221 |
| `src/generic/stage1/utf8_validator.h` | 2177 | 72 |
| `src/generic/stage1/json_string_scanner.h` | 4129 | 100 |
| `src/generic/stage1/json_escape_scanner.h` | 6809 | 151 |
| `src/generic/stage1/json_comment_scanner.h` | 4840 | 155 |
| `src/generic/stage1/json_comment_stripper.h` | 14388 | 344 |
| `src/generic/stage1/json_minifier.h` | 4082 | 117 |
| `src/generic/stage1/json_scanner.h` | 6970 | 151 |
| `src/generic/stage1/buf_block_reader.h` | 6153 | 145 |
| `src/generic/stage1/find_next_document_index.h` | 16919 | 423 |

### Stage 2 磁带构建与数字字符基础（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/generic/stage2/tape_builder.h` | 24283 | 468 |
| `src/generic/stage2/tape_writer.h` | 4235 | 132 |
| `src/generic/stage2/stringparsing.h` | 14874 | 341 |
| `src/generic/stage2/json_iterator.h` | 15639 | 393 |
| `include/simdjson/generic/atomparsing.h` | 6583 | 167 |
| `include/simdjson/generic/numberparsing.h` | 73127 | 1712 |
| `include/simdjson/generic/jsoncharutils.h` | 3541 | 104 |
| `include/simdjson/internal/fast_float.h` | 183866 | 5127 |
| `include/simdjson/internal/numberparsing_tables.h` | 32232 | 717 |
| `src/internal/jsoncharutils_tables.cpp` | 13497 | 197 |
| `src/internal/numberparsing_tables.cpp` | 31287 | 680 |

### DOM、输入填充与文档流接口（12 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `include/simdjson/padded_string.h` | 12364 | 383 |
| `include/simdjson/padded_string-inl.h` | 18381 | 588 |
| `include/simdjson/dom/parser.h` | 40948 | 789 |
| `include/simdjson/dom/parser-inl.h` | 13993 | 347 |
| `include/simdjson/dom/document.h` | 2461 | 94 |
| `include/simdjson/dom/document-inl.h` | 5774 | 175 |
| `include/simdjson/dom/element.h` | 23886 | 629 |
| `include/simdjson/dom/element-inl.h` | 24634 | 627 |
| `include/simdjson/dom/document_stream.h` | 12307 | 347 |
| `include/simdjson/dom/document_stream-inl.h` | 19058 | 497 |
| `include/simdjson/minify.h` | 2688 | 65 |
| `include/simdjson/jsonpathutil.h` | 13146 | 357 |

### On-Demand 状态机与查询接口（14 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `include/simdjson/generic/ondemand/parser.h` | 30787 | 554 |
| `include/simdjson/generic/ondemand/parser-inl.h` | 26909 | 636 |
| `include/simdjson/generic/ondemand/document.h` | 70509 | 1465 |
| `include/simdjson/generic/ondemand/document-inl.h` | 77593 | 1524 |
| `include/simdjson/generic/ondemand/value.h` | 49012 | 1101 |
| `include/simdjson/generic/ondemand/value-inl.h` | 35778 | 843 |
| `include/simdjson/generic/ondemand/value_iterator.h` | 24391 | 547 |
| `include/simdjson/generic/ondemand/value_iterator-inl.h` | 60486 | 1339 |
| `include/simdjson/generic/ondemand/object.h` | 33496 | 681 |
| `include/simdjson/generic/ondemand/object-inl.h` | 28145 | 629 |
| `include/simdjson/generic/ondemand/array.h` | 13232 | 318 |
| `include/simdjson/generic/ondemand/array-inl.h` | 13180 | 332 |
| `include/simdjson/generic/ondemand/key_selector.h` | 64282 | 1403 |
| `include/simdjson/generic/ondemand/raw_json_string.h` | 10991 | 249 |

### 后端实现与实现分派（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/simdjson.cpp` | 1192 | 53 |
| `src/implementation.cpp` | 14098 | 360 |
| `src/fallback.cpp` | 27280 | 671 |
| `src/haswell.cpp` | 6023 | 170 |
| `src/icelake.cpp` | 11557 | 307 |
| `src/westmere.cpp` | 6089 | 174 |
| `src/arm64.cpp` | 7706 | 198 |
| `src/lsx.cpp` | 5132 | 145 |
| `src/internal/isadetection.h` | 10642 | 331 |

### 测试与模糊测试文本（12 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `tests/dom/basictests.cpp` | 103432 | 2726 |
| `tests/dom/errortests.cpp` | 11013 | 334 |
| `tests/dom/document_stream_tests.cpp` | 118694 | 2999 |
| `tests/dom/parse_many_test.cpp` | 7605 | 204 |
| `tests/dom/unpadded_tests.cpp` | 18860 | 489 |
| `tests/dom/padding_contents_tests.cpp` | 12698 | 280 |
| `tests/dom/big_integer_tests.cpp` | 6528 | 196 |
| `tests/ondemand/ondemand_error_tests.cpp` | 40685 | 1028 |
| `tests/ondemand/ondemand_document_stream_tests.cpp` | 157657 | 3704 |
| `tests/ondemand/ondemand_number_tests.cpp` | 51632 | 1271 |
| `tests/ondemand/ondemand_validate_tests.cpp` | 16239 | 452 |
| `fuzz/fuzz_utf8.cpp` | 2619 | 80 |

### 设计文档（4 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `doc/basics.md` | 225348 | 4707 |
| `doc/dom.md` | 47334 | 1026 |
| `doc/ondemand_design.md` | 41818 | 784 |
| `doc/parse_many.md` | 25476 | 486 |

<!-- kb-navigation:start -->

- [simdjson-v5.5.0/](simdjson-v5.5.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
