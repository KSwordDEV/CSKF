# nanopb 编解码与字段约束边界

本专题以 nanopb 仓库（标签 `nanopb-0.4.9.3`，annotated tag 对象 `bd0de7eeb45290fa522bf18e61fc4b2ae72757fc`，解引用提交 `93550bb52a6216a7396d0a168a42b3a88223d811`，提交日期 2026-11-11）为样本，拆解“不可信 protobuf 线格式字节进入 C 解码器”这条链路上，wire type 与 tag 校验、varint 与 zigzag 边界、字段描述符的 LTYPE/HTYPE/ATYPE 位域与 1/2/4/8 字宽度、`max_size`/`max_length`/`max_count`/`fixed_length`/`fixed_count` 等字段约束、oneof 与回调安全开关、`PB_MESSAGE_NESTING_MAX` 嵌套深度、`PB_ENABLE_MALLOC` 下的分配与 `pb_release()` 释放、生成器选项合并以及 0.4.9.3 安全修复声明分别在哪些检查点被约束。重点不是“如何调用 nanopb 编解码”，而是“生成期把 `.proto`/`.options` 翻译成哪些 C 成员与描述符字段、运行时在哪些错误路径拒绝畸形输入、失败后如何清理、检测方能在返回值与错误文本中看到什么、哪些结论只是静态推演”。

内容全部来自公开仓库固定提交的源码、文档、生成器脚本、测试定义、构建元数据与许可声明的静态阅读和文本分析。没有安装、编译、启动或执行 nanopb、protoc、CMake、Bazel、SCons、C 编译器、Python protobuf、测试驱动或任何依赖；没有运行任何代码生成、编解码往返、测试、模糊测试、示例服务或网络探测。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、线格式/wire type/tag、varint/zigzag/定长字段、LTYPE/HTYPE/ATYPE 与描述符宽度、描述符迭代器/pb_common、编码器字段筛选/packed/两遍编码/流上限、解码器 tag/未知字段/子消息/oneof/repeated、字段大小与数量上限、回调与流式 API/嵌套深度/oneof 回调边界、错误路径/默认值/分配与 pb_release、生成器/.options/descriptor/大小断言、安全模型/迁移差异/0.4.9.3 修复声明、构建集成与测试入口、版本声明/许可/归档校验、检测衔接/已知缺口/静态边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段注释的篇目索引、节选数（共 124 处）与覆盖文件/行号范围（去重 45 个归档文件）、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-线格式与编码基础注释.md](拆解注释/01-线格式与编码基础注释.md) | `pb.h` 的版本/嵌套深度/安全开关、字段类型位域、`pb_msgdesc_t`、bytes 结构、wire type、变宽描述符与错误宏；`pb_common.c` 的描述符还原、按 tag 查找、默认回调与 UTF-8 校验；`pb_encode.h` 的输出流与扩展标志；`pb_encode.c` 的写出上限、数组 packed/unpacked、proto3 默认值、字段分派、varint/zigzag、tag、定长/bytes/字符串编码（22 处节选，覆盖 4 个文件） |
| [拆解注释/02-解码核心错误路径与内存分配注释.md](拆解注释/02-解码核心错误路径与内存分配注释.md) | `pb_decode.h` 的输入流、解码标志与子流接口；`pb_decode.c` 的读取/EOF、varint32/64 溢出、跳过未知字段、字符串子流/深度、wire type 匹配、静态/指针/packed/回调字段、分配溢出、默认值、主循环/固定数量连续性、定界解码、union 与递归释放、基础标量、窄化整数、bytes/string、子消息/定长 bytes 与 double 转 float（24 处节选，覆盖 2 个文件） |
| [拆解注释/03-生成器与字段约束注释.md](拆解注释/03-生成器与字段约束注释.md) | `nanopb.proto` 的字段类型/容量/生成选项与 1010 扩展；`nanopb_generator.py` 的 `varint_max_size()`、`Field` 建模与 C 成员、`data_size()`/`encoded_size()`、按 tag 排序的 FIELDLIST、自动描述符宽度阈值、头/源文件生成、64 kB/required/double 检查、选项解析与 CLI/插件；`docs/reference.md`、`docs/concepts.md`、`docs/migration.md` 的编译选项、数据类型与 0.4.9.3 oneof 回调迁移（26 处节选，覆盖 5 个文件） |
| [拆解注释/04-字段约束与测试边界注释.md](拆解注释/04-字段约束与测试边界注释.md) | `tests/alltypes/` 的选项、proto 与编解码断言；`fixed_count` 的静态/指针固定数组、错误文本与释放；`field_size_16` 的大 tag/描述符宽度；`message_sizes` 尺寸核算；`max_depth` 嵌套深度；`oneof`、自定义输入流、回调、UTF-8 校验、varint/repeated/packed/未知字段/消息终止/分配溢出单元测试（26 处节选，覆盖 16 个文件） |
| [拆解注释/05-安全模型示例构建与许可注释.md](拆解注释/05-安全模型示例构建与许可注释.md) | `docs/security.md` 可信/不可信分界、六条不变量与进一步风险；`docs/concepts.md` 流规则/framing/九类错误；`docs/whats_new.md` 新描述符格式、函数名回调与 `submsg_callback`、UTF-8/浮点转换；`docs/index.md` 结构/特性/限制；`README.md` 使用流程；`CHANGELOG.txt` 0.4.9.3 修复；`LICENSE.txt` 许可；CMake/Bazel/Swift 构建元数据；`examples/simple`、`network_server`、`using_union_messages`；`extra/nanopb.mk` 与 `tests/Makefile`（26 处节选，覆盖 19 个文件） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `nanopb-0.4.9.3`、annotated tag 对象/标签者/标签时间/消息与签名未验证、解引用提交/树/父提交/作者/提交者/时间/主题、版本声明与许可、全树扫描统计、未选目录分布、六个分组体量、90 个归档文件的完整清单（路径/字节/行数）、2 个无末尾换行文件、5 个文件 14 行禁用字面量类别与行号、校验方式与静态边界 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `nanopb-0.4.9.3/AUTHORS.txt`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/nanopb编解码与字段约束边界.md) | 已归档并复制选定文件的来源、仅登记未复制全文的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为标签 `nanopb-0.4.9.3` 解引用的提交 `93550bb52a6216a7396d0a168a42b3a88223d811`（annotated tag 对象 `bd0de7eeb45290fa522bf18e61fc4b2ae72757fc`，标签者 `Petteri Aimonen <jpa@git.mail.kapsi.fi>`，标签时间戳 `1794397769 +0200` 即 `2026-11-11T13:49:29+02:00`，标签消息 `v0.4.9.3`，标签对象中未见 PGP 签名段且签名未验证；提交树 `863d3231db253cfd22bcb7f27d9be0a3c4cf5562`，父提交 `05a31ef6127fae6d52cd576a4397fc4c1e6e9319`，作者与提交者均为 `Petteri Aimonen <jpa@git.mail.kapsi.fi>`，作者/提交时间戳 `1794397757 +0200` 即 `2026-11-11T13:49:17+02:00`，提交主题 `Publishing nanopb-0.4.9.3`，取得与归档日期 2026-12-23）；`pb.h` L78 声明 `NANOPB_VERSION "nanopb-0.4.9.3"`，`CMakeLists.txt` L3、`MODULE.bazel` L3、`conanfile.py`、`CHANGELOG.txt` L1、`docs/migration.md` L9 均对应 0.4.9.3，`library.json` 使用 `0.4.93`；全树 655 个条目（651 个普通文件 blob、4 个符号链接、0 个 gitlink），合规候选 630 个，归档 90 个、仅登记未复制 540 个、非合规普通文件 21 个；归档 90 个文件共 694,745 字节、18,206 行，单文件最大 `generator/nanopb_generator.py`（118,619 字节、2,835 行），分六组：根目录 19 个 / 223,796 字节 / 6,163 行、生成器 15 个 / 198,150 字节 / 4,882 行、文档 8 个 / 130,779 字节 / 3,061 行、示例 26 个 / 32,107 字节 / 1,120 行、构建辅助 4 个 / 22,386 字节 / 640 行、测试 18 个 / 87,527 字节 / 2,340 行。
2. 读第 3～7 章，对照 [01 注释](拆解注释/01-线格式与编码基础注释.md)：`pb.h` L440-447 的 wire type（0 varint、1 64 位、2 长度前缀、5 32 位、255 内部 packed 标记）与 `pb_encode_tag()` 的 `(field_number << 3) | wiretype`；`pb_decode_tag()` 拆分 tag/wire type、裸零 tag 仅在 `PB_DECODE_NULLTERMINATED` 下接受、非法 wire type 报 `invalid wire_type`；varint 的 7 位分组、负数 10 字节、32/64 位溢出规则与 `integer too large` 窄化检查；`pb.h` 的 LTYPE/HTYPE/ATYPE 位域、`pb_size_t` 默认 `uint_least16_t`、`PB_FIELD_32BIT` 放宽与 1/2/4/8 字描述符；`pb_common.c` 的 `load_descriptor_values()`、按 tag 顺序查找与 `pb_validate_utf8()`；`pb_encode.c` 的 `pb_write()` 上限、packed/unpacked 数组、proto3 默认值跳过、`missing required field`、DELIMITED/NULLTERMINATED、子消息两遍编码与 `submsg size changed`、bytes/string 边界。
3. 读第 8～11 章，对照 [02 注释](拆解注释/02-解码核心错误路径与内存分配注释.md)：`pb_read()` 的 `end-of-stream`、`pb_decode_varint32_eof()` 的第 28 位检查与 32 位溢出、`pb_make_string_substream()` 的 `max depth`；`decode_basic_field()` 的 wire type 匹配、`decode_static_field()` 的数组溢出与 oneof 清理、`allocate_field()` 的溢出检查与失败保留旧指针、packed 指针 repeated 的 `too many array entries`、固定数量指针数组的首次整体分配；`pb_decode_inner()` 的主循环、`zero tag`、未知字段跳过与固定数量字段连续性错误；`pb_field_set_to_default()`、`pb_decode_ex()` 的定界子流与失败清理、`pb_release_single_field()` 的截断释放与 0.4.9.3 修复；`pb_dec_varint()` 的窄化检查、`pb_dec_bytes()`/`pb_dec_string()` 的容量与 NUL 终止、子消息子流与定长 bytes 特例、double 转 float 保留 NaN。
4. 读第 5、9、12 章，对照 [03 注释](拆解注释/03-生成器与字段约束注释.md)：`nanopb.proto` 的 FieldType/IntSize/DescriptorSize 与 `NanoPBOptions` 全部字段、扩展号 1010；生成器 `Field.__init__()` 对 `max_length`→`max_size = max_length + 1`、repeated 静态化、`fixed_count`、proto3、`fallback_type`、`fixed_length` bytes、`submsg_callback` 与 `fixed_count` 冲突的处理；`data_size()`/`encoded_size()` 的上界估算；`fields_declaration()` 按 tag 排序与 `_CALLBACK`/`_DEFAULT`/`_MSGTYPE`；`required_descriptor_width()` 的 8/4/2/1 字阈值（`>0xFFFF`、`>0x3FF`/`>0xFFFF`/`>0x0FFF`、`>0x3F`/`>0xFF`）与 `fields_definition()` 的 `PB_BIND`；头/源文件的版本 40 守卫、64 kB 的 `PB_FIELD_32BIT` 检查、required 超 64 与 `double` 8 字节断言、`.options` 解析与合并、`main_cli()` 的 protoc 调用及 UTF-8 写文件；`docs/reference.md`、`docs/concepts.md`、`docs/migration.md` 的编译选项、数据类型与 0.4.9.3 oneof 回调迁移。
5. 读第 8～11、14 章，对照 [04 注释](拆解注释/04-字段约束与测试边界注释.md)：`tests/alltypes/` 的全类型选项与编解码断言；`fixed_count` 的静态/指针数组、6 字节成功、8 字节 `array overflow`、4 字节 `wrong size for fixed count field`、任意 `0xAA` 初始化与分配计数归零；`field_size_16` 的大 tag 与 `DS_8`；`message_sizes` 尺寸核算；`max_depth` 的 9 层解码 `max depth`（测试 SConscript 未归档，阈值 8）；`oneof.proto`（无末尾换行，32 行）；自定义输入流在短读时把 `bytes_left` 置 0；回调样例与 UTF-8 边界用例；`decode_unittests` 的 varint、repeated/packed/未知字段、消息终止/零 tag/非法 tag 与 `allocate_field()` 溢出测试。
6. 读第 10、13～15 章，对照 [05 注释](拆解注释/05-安全模型示例构建与许可注释.md)：`docs/security.md` 的可信/不可信分界、六条不变量（读取不超 `bytes_left`、写出不超 `max_size`、不越界、解码后内部一致、编码输出合法、分配可释放）与栈/回调/流上限/超时/分配限制；`docs/concepts.md` 的流规则、四类 framing 辅助与九类错误；`docs/whats_new.md` 的新描述符格式、函数名回调、`submsg_callback`、UTF-8 校验与 double/float 转换；`docs/index.md` 的运行时组成与限制（不支持 groups、未知字段不保留、无反射、数值数组总是 packed、循环仅回调/malloc、无稳定 ABI）；`README.md` 的两步使用流程；`CHANGELOG.txt` 的 0.4.9.3 安全修复；`LICENSE.txt` 的 zlib 风格三条款；CMake/Bazel/Swift 构建元数据；`examples/simple`、`network_server`（含路径长度检查与 `DIR*` 回调，但不含目录访问策略）、`using_union_messages`；`extra/nanopb.mk` 与 `tests/Makefile`。
7. 读 [检测映射.md](检测映射.md)。先看“未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则”的声明，再用 C1～C9 检查观测点覆盖；C1～C9 依次覆盖 tag/wire type/varint、字段容量约束、oneof/回调/嵌套深度、未知字段/扩展/required、子消息/packed/fixed_count 连续性、指针分配/释放、流边界与两遍编码、生成器选项/描述符宽度/64 kB、构建宏/版本/0.4.9.3 修复声明。第 6 节只是纯文字查询与验证方向草稿，第 7 节隔离验证设计未执行。
8. 需要核对原文、归档字节、未选范围、禁用字面量行号或无末尾换行文件时，读 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[拆解注释/README.md](拆解注释/README.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/nanopb编解码与字段约束边界.md)；主文第 16 章汇总已知缺口与静态边界。

## 证据状态

- 静态来源：GitHub 仓库 `nanopb/nanopb` 标签 `nanopb-0.4.9.3`（annotated tag 对象 `bd0de7eeb45290fa522bf18e61fc4b2ae72757fc`，解引用提交 `93550bb52a6216a7396d0a168a42b3a88223d811`，提交日期 2026-11-11）的 90 个选定文件，共 694,745 字节、18,206 行，单文件最大 `generator/nanopb_generator.py`（118,619 字节、2,835 行）；逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,704 字节，SHA-256 为 `3ce3a7508cfd08d2bdb3302cd320c961be540db87a495347dec42878966ca45c`）。行号均相对 `上游原文/nanopb-0.4.9.3/`；90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部为合法 UTF-8；其中 `examples/network_server/common.h`（175 字节、9 行）与 `tests/oneof/oneof.proto`（589 字节、32 行）原始字节没有末尾换行，按原始字节归档且哈希按原始字节计算，未补换行、未转码；5 个归档文件 14 行含上游自带禁用字面量（按 T1/T2/T6 类别登记，均未在节选或自写文档中引用）；其余 540 个合规候选只登记未复制，21 个非合规普通文件与 4 个符号链接未归档。
- 源码分析：主文（16 个二级章节，去代码块 11,137 汉字）、五篇逐段注释（共 124 处上游原文精确节选，去重覆盖 45 个归档文件，代码内容未改动）与检测映射中的调用链、常量、默认值、分支与差异均来自上述归档文件；所有编解码路径、错误文本、描述符宽度、生成器选项、固定数量/指针/回调/释放与构建语义均为静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 nanopb、protoc、CMake、Bazel、SCons、Python protobuf、C 编译器、测试驱动或任何依赖，未执行任何代码生成、编解码往返、分配跟踪、示例、测试、覆盖率、模糊测试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象；未访问 GitHub issue/PR/GHSA 页面或其他外部页面，未验证 PGP 签名，标签对象中亦未见签名段）。
- 已知缺口：未选的 540 个合规候选中 `tests/` 464 个（`regression/` 200、`fuzztest/` 16、`site_scons/` 12、`typename_mangling/` 10、`common/` 8 及其余测试子目录）、`examples/` 16 个、`.github/` 14 个、`build-tests/` 12 个、`extra/` 8 个、根目录 5 个、`spm-test/` 5 个、`tools/` 5 个、`spm_headers/` 4 个、`docs/` 4 个、`spm_resources/`/`conan-wrapper/`/`zephyr/` 各 1 个未归档，因此完整回归/模糊语料、完整构建组合与平台打包无法逐项核对；五篇注释只节选 45 个归档文件，其余 45 个归档文件只在主文或说明中按路径/行号引用；未在 Windows、32 位、大小端、各编译宏组合下实测；`tests/max_depth/SConscript` 未归档，嵌套深度 8 的测试配置无法从归档直接复核；`CHANGELOG.txt` 的 GHSA/issue/PR 编号未访问核对；PGP 签名未验证；`library.json` 的 `0.4.93` 与其它元数据的 `0.4.9.3` 差异未做发布页核对。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/nanopb编解码与字段约束边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/nanopb/nanopb>，标签 `nanopb-0.4.9.3`（annotated tag 对象 `bd0de7eeb45290fa522bf18e61fc4b2ae72757fc`，标签者 `Petteri Aimonen <jpa@git.mail.kapsi.fi>`，标签时间戳 `1794397769 +0200` 即 `2026-11-11T13:49:29+02:00`，标签消息 `v0.4.9.3`，无 PGP 签名段且签名未验证；解引用提交 `93550bb52a6216a7396d0a168a42b3a88223d811`，提交树 `863d3231db253cfd22bcb7f27d9be0a3c4cf5562`，父提交 `05a31ef6127fae6d52cd576a4397fc4c1e6e9319`，作者与提交者均为 `Petteri Aimonen <jpa@git.mail.kapsi.fi>`，时间戳 `1794397757 +0200` 即 `2026-11-11T13:49:17+02:00`，提交主题 `Publishing nanopb-0.4.9.3`），取得日期 2026-12-23。`LICENSE.txt`（20 行、898 字节）为 zlib 风格三条款文本，版权行 `Copyright (c) 2011 Petteri Aimonen <jpa at nanopb.mail.kapsi.fi>`；`conanfile.py` 标注 `license = "zlib"`，`BUILD.bazel` L16 标注 `licenses(["notice"])`；`CHANGELOG.txt` 首段列出 0.4.9.3 的安全修复与生成器/构建修复；`docs/migration.md` L9-23 说明 oneof 内回调默认禁用与推荐替代选项。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/nanopb-0.4.9.3/` 共 90 个文件、694,745 字节、18,206 行，单文件最大 `generator/nanopb_generator.py`（118,619 字节、2,835 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节并逐文件用 `sha1("blob " + 长度 + "\\0" + 原始字节)` 与对象树 blob SHA-1 复核，0 个不匹配，未复制工作区副本，未检出 Git 历史与其它分支；全部为 LF 换行、无 CR，`examples/network_server/common.h` 与 `tests/oneof/oneof.proto` 原始字节没有末尾换行，归档保留原始字节；归档中 5 个文件 14 行含上游自带禁用字面量（`docs/migration.md` L428 T6；`generator/nanopb_generator.py` L1443、L2093、L2275、L2292、L2360 T6；`generator/proto/google/protobuf/descriptor.proto` L213、L459、L623、L644、L831、L958 T1；`pb_decode.c` L661 T2；`tests/SConstruct` L153 T1），均未在节选或自写文档中引用原词。
- 仅登记未复制：540 个未选合规候选（`tests/`、`examples/`、`.github/workflows/`、`build-tests/`、`extra/` 其余、根目录隐藏/配置、`spm-test/`、`tools/`、`spm_headers/` 普通文件、`docs/` 其余、`spm_resources/`、`conan-wrapper/`、`zephyr/`），21 个非合规普通文件与 4 个符号链接，构建与测试工具链（protoc、CMake、Bazel、SCons、C 编译器、Python 依赖），第三方运行/打包组件与真实协议输入；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/nanopb编解码与字段约束边界.md)。

## 相邻目录

- [编码与解析](../README.md)：上级分类目录，包含本专题与其它编码/解析类专题。
- [Web 安全](../../README.md)：上级分类目录。
- [Zstandard 帧解析与解压边界](../Zstandard帧解析与解压边界/README.md)：压缩帧解析、状态机与资源边界方向。
- [simdjson 解析与深度边界](../simdjson解析与深度边界/README.md)：文本解析器边界与嵌套深度方向。
- [RE2 正则引擎与线性时间匹配边界](../RE2正则引擎与线性时间匹配边界/README.md)：输入约束与线性时间保证方向。
- [PyYAML 解析与标签构造边界](../PyYAML解析与标签构造边界/README.md)：结构化文本解析与构造边界方向。
- [gRPC 与网关边界](../../gRPC与网关边界/README.md)：协议传输、序列化与网关边界方向。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
