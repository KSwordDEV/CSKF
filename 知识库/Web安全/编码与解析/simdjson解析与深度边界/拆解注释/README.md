# 拆解注释索引：simdjson 解析与深度边界

本目录包含五篇逐段拆解注释，对 simdjson 标签 `v5.5.0`（annotated tag 对象 `5944e49b46fcad12cb6ca4d12d632263992e95d0`，解引用提交 `a4d43ea3620344f64e058a896ed9c9237f57d924`，提交日期 2026-12-20）的公共头、错误模型、实现选择、Stage 1 结构索引与扫描器、Stage 2 磁带与字符串/数字解析、DOM 与 On-Demand 深度边界、后端实现、测试与构建文档做原文节选和导读。五篇共 134 处节选，覆盖 60 个归档文件，全部节选由构建脚本从 `上游原文/simdjson-v5.5.0/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 simdjson、CMake、编译器、测试或任何依赖，未运行任何解析、校验、构建或测试，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-入口错误模型与实现选择注释.md](01-入口错误模型与实现选择注释.md) | 24 | 9 | `include/simdjson/base.h` L28-L80（节选 28-32、42-49、61-80）<br>`include/simdjson/error.h` L12-L148（节选 12-19、20-57、94-107、111-148）<br>`include/simdjson/error-inl.h` L10-L42（节选 10-12、25-42）<br>`include/simdjson/common_defs.h` L25-L395（节选 25-36、52-66、308-345、372-395）<br>`include/simdjson/simdjson_version.h` L1-L26（节选 1-26）<br>`include/simdjson.h` L37-L65（节选 37-65）<br>`include/simdjson/implementation.h` L39-L128（节选 39-75、86-116、119-128）<br>`include/simdjson/implementation_detection.h` L6-L105（节选 6-21、37-71、91-105）<br>`src/implementation.cpp` L214-L351（节选 214-245、292-318、327-351） |
| [02-Stage1结构索引与UTF8注释.md](02-Stage1结构索引与UTF8注释.md) | 28 | 11 | `src/generic/stage1/json_structural_indexer.h` L94-L511（节选 94-124、160-178、197-232、243-275、277-304、320-373、377-430、432-460、477-511）<br>`src/generic/stage1/json_scanner.h` L39-L144（节选 39-71、109-144）<br>`src/generic/stage1/json_string_scanner.h` L14-L93（节选 14-38、62-93）<br>`src/generic/stage1/json_escape_scanner.h` L50-L74（节选 50-74）<br>`src/generic/stage1/json_comment_scanner.h` L31-L147（节选 31-65、81-134、136-147）<br>`src/generic/stage1/buf_block_reader.h` L66-L133（节选 66-82、96-114、116-133）<br>`src/generic/stage1/find_next_document_index.h` L14-L119（节选 14-58、60-119）<br>`src/generic/stage1/utf8_lookup4_algorithm.h` L23-L104（节选 23-42、44-104）<br>`src/generic/stage1/utf8_validator.h` L19-L61（节选 19-61）<br>`src/generic/stage1/json_minifier.h` L37-L110（节选 37-52、81-110）<br>`src/generic/stage1/json_comment_stripper.h` L15-L35（节选 15-35） |
| [03-Stage2磁带字符串与数字注释.md](03-Stage2磁带字符串与数字注释.md) | 27 | 7 | `src/generic/stage2/tape_builder.h` L104-L448（节选 104-129、320-361、363-405、414-441、443-448）<br>`src/generic/stage2/tape_writer.h` L71-L125（节选 71-84、98-113、115-125）<br>`src/generic/stage2/json_iterator.h` L125-L386（节选 125-147、160-172、205-235、327-355、357-386）<br>`src/generic/stage2/stringparsing.h` L23-L235（节选 23-43、51-99、151-207、209-235）<br>`include/simdjson/generic/atomparsing.h` L61-L160（节选 61-95、120-160）<br>`include/simdjson/generic/numberparsing.h` L66-L1007（节选 66-103、536-559、721-769、808-860、905-961、963-1007）<br>`include/simdjson/generic/jsoncharutils.h` L17-L79（节选 52-79、17-38） |
| [04-DOM与OnDemand深度边界注释.md](04-DOM与OnDemand深度边界注释.md) | 27 | 13 | `include/simdjson/padded_string-inl.h` L35-L56（节选 35-56）<br>`include/simdjson/dom/document-inl.h` L28-L65（节选 28-65）<br>`include/simdjson/dom/parser.h` L584-L600（节选 584-600）<br>`include/simdjson/dom/parser-inl.h` L192-L342（节选 192-207、228-253、314-342）<br>`include/simdjson/dom/document_stream-inl.h` L348-L426（节选 348-384、390-426）<br>`include/simdjson/generic/ondemand/parser.h` L21-L393（节选 21-30、54-117、359-393）<br>`include/simdjson/generic/ondemand/parser-inl.h` L24-L533（节选 24-66、82-100、132-156、162-185、376-400、509-533）<br>`include/simdjson/generic/ondemand/document-inl.h` L40-L82（节选 40-82）<br>`include/simdjson/generic/ondemand/value_iterator-inl.h` L60-L512（节选 60-85、87-117、125-132、495-512）<br>`include/simdjson/generic/ondemand/value-inl.h` L484-L507（节选 484-507）<br>`include/simdjson/generic/ondemand/key_selector.h` L741-L1130（节选 741-798、1095-1130）<br>`include/simdjson/generic/ondemand/raw_json_string.h` L13-L35（节选 13-35）<br>`include/simdjson/minify.h` L12-L48（节选 12-48） |
| [05-后端分派测试构建与文档注释.md](05-后端分派测试构建与文档注释.md) | 28 | 20 | `src/simdjson.cpp` L1-L52（节选 1-52）<br>`src/haswell.cpp` L41-L72（节选 41-72）<br>`src/icelake.cpp` L43-L94（节选 43-94）<br>`src/fallback.cpp` L44-L664（节选 44-73、510-564、566-608、639-664）<br>`src/internal/isadetection.h` L77-L109（节选 77-109）<br>`fuzz/fuzz_utf8.cpp` L35-L79（节选 35-79）<br>`tests/dom/errortests.cpp` L163-L235（节选 163-208、211-235）<br>`tests/dom/big_integer_tests.cpp` L9-L49（节选 9-49）<br>`tests/dom/unpadded_tests.cpp` L30-L59（节选 30-59）<br>`tests/dom/padding_contents_tests.cpp` L1-L34（节选 1-34）<br>`tests/ondemand/ondemand_validate_tests.cpp` L235-L266（节选 235-266）<br>`tests/ondemand/ondemand_error_tests.cpp` L223-L312（节选 223-271、273-312）<br>`tests/dom/document_stream_tests.cpp` L2052-L2100（节选 2052-2100）<br>`CMakeLists.txt` L31-L365（节选 31-47、349-365）<br>`cmake/implementation-flags.cmake` L26-L54（节选 26-54）<br>`README.md` L301-L312（节选 301-312）<br>`SECURITY.md` L1-L7（节选 1-7）<br>`doc/basics.md` L4252-L4316（节选 4252-4262、4273-4282、4301-4316）<br>`doc/ondemand_design.md` L714-L740（节选 714-740）<br>`doc/parse_many.md` L322-L329（节选 322-329） |
| 合计 | 134 | 60 | 五篇合计覆盖 60 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 60 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/simdjson-v5.5.0/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| 01 | 第 3、14 章 | 全局上限与 `stream_format`、`error_code` 枚举与 `is_fatal`、结果转换重载、异常/NaN/尾随逗号与开发检查宏、实现抽象接口、实现 ID 与编译期裁剪、可用实现优先级与 `SIMDJSON_FORCE_IMPLEMENTATION` 覆盖、激活实现单例与全局转发 |
| 02 | 第 5、6、15 章 | 结构索引批量写入、`trim_partial_utf8`、`index` 快速路径与 `index_small`、扫描器与字符串/转义/注释状态、`finish` 的流式与 RFC 7464/逗号分隔切分、`buf_block_reader` 的填充与无填充读取、`find_next_document_index`、UTF-8 错误位与查表校验、`json_minifier` 与 `json_comment_stripper` |
| 03 | 第 7、8、9 章 | `tape_builder` 的无填充分派、原子与 NaN/Inf 校验、容器计数饱和、`tape_writer` 位布局与 bigint 条目、`json_iterator` 根括号检查与深度检查、字符串转义表与代理对处理、`parse_string_safe` 边界保护、`atomparsing`、`compute_float_64`/慢路径/指数与 `write_float`/`parse_number` 的 BIGINT 判定、`codepoint_to_utf8` |
| 04 | 第 4、10、11、12、13、15 章 | `allocate_padded_buffer`、`document::allocate` 容量估算与回滚、DOM `parse_many` 删除右值与 BOM/数组剥离、`parse_unpadded`、`ensure_capacity`、`document_stream` 的 `truncated_bytes`/有界批次/`run_stage1`、On-Demand 批大小常量与 `iterate` 契约、`allocate`、`iterate_allow_incomplete_json`、`visit_one_pass` 深度检查、`document::validate`、值迭代器深度与根对象检查、路径遍历深度保护、`key_selector` 限制与扫描、`raw_json_string`、`minify`/`strip_comments` |
| 05 | 第 14、15、16 章 | `src/simdjson.cpp` 单编译单元、haswell 字符分类、icelake AVX-512 UTF-8 检查器、fallback 扫描/压缩/校验/Stage 2、ISA 检测与第三方许可头、UTF-8 实现一致性模糊测试、填充与分配上限测试、大整数测试、`parse_unpadded` 对照测试、padding 内容测试、On-Demand 深度与错误测试、文档流测试、CMake 版本与扩展开关、实现裁剪脚本、README 许可段、SECURITY 联系入口、`doc/basics.md` 深度与合规说明、`doc/ondemand_design.md` 限制、`doc/parse_many.md` 的 `truncated_bytes()` 语义 |

主文第 1、2、3、16 章提供版本、归档取舍、总体架构、检测衔接与缺口，五篇注释分别覆盖主文第 3 至 15 章的核心源码与测试；[检测映射.md](../检测映射.md) 的 C1～C9 则把注释中的错误码、深度检查、容量与 padding 约束、数字/字符串边界和运行时分派转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行尾 `\r` 会被去除，其余字节与内容保持原样；因此如果要在本地复核，建议直接对 `上游原文/simdjson-v5.5.0/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、错误文本、常量值与分支描述都来自这一固定提交；在阅读 [上游原文/README.md](../上游原文/README.md) 时可以对照分组与体量说明，判断某个源文件是否完整归档。

需要特别留意归档边界与禁用语汇：`src/internal/error_tables.cpp`、`src/from_chars.cpp`、`src/to_chars.cpp`、`src/internal/simdprune_tables.cpp`、`include/simdjson/dom/serialization*`、`include/simdjson/generic/ondemand/logger.h`、`include/simdjson/generic/ondemand/token_iterator.h` 等未在 90 文件归档内，因此错误消息文本、序列化细节、日志行格式与部分迭代器内部状态只能按归档内的调用点、测试文本与头文件接口描述，不能从归档原文逐项核对。归档中 `CMakeLists.txt`、`cmake/implementation-flags.cmake`、`src/icelake.cpp`、`src/generic/stage2/tape_builder.h`、`include/simdjson/dom/document_stream-inl.h`、`include/simdjson/generic/ondemand/array.h`、`include/simdjson/generic/ondemand/object.h` 含有上游自带的标记或注释词，这些词属于本专题自写文档的禁用语汇，五篇节选均已避开对应行，讲解也未引用原词。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、10,336 字节，自身 SHA-256 为 `bee315d62691c61a0cf832c1597d184a421a284887845ad947df08e029d3167f`，首行为 `simdjson-v5.5.0/CMakeLists.txt`，末行为 `simdjson-v5.5.0/tests/ondemand/ondemand_validate_tests.cpp`；用 `sha256sum -c` 或等价工具在 `上游原文/` 目录下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/simdjson-v5.5.0/` 读取 1-based 闭区间，逐行与代码块比较；本专题归档为 LF 换行、无 CR，构建脚本只去除行尾 `\r`。归档中有 14 个文件原始字节结尾没有换行（清单见 [上游原文/README.md](../上游原文/README.md)），比较时应保留原字节，不要给文件补换行。
3. 核对节选数量与索引：五篇导语分别声明“节选 24 处”“节选 28 处”“节选 27 处”“节选 27 处”“节选 28 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 134 处、去重覆盖 60 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；Markdown 自写文件均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `bee315d6…` 与 10,336 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 simdjson、CMake、编译器或任何依赖，未执行任何解析、校验、构建、测试或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-入口错误模型与实现选择注释.md](01-入口错误模型与实现选择注释.md)
- [02-Stage1结构索引与UTF8注释.md](02-Stage1结构索引与UTF8注释.md)
- [03-Stage2磁带字符串与数字注释.md](03-Stage2磁带字符串与数字注释.md)
- [04-DOM与OnDemand深度边界注释.md](04-DOM与OnDemand深度边界注释.md)
- [05-后端分派测试构建与文档注释.md](05-后端分派测试构建与文档注释.md)

<!-- kb-navigation:end -->
