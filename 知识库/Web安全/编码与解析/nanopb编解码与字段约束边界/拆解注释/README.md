# 拆解注释索引：nanopb 编解码与字段约束边界

本目录包含五篇逐段拆解注释，对 nanopb 标签 `nanopb-0.4.9.3`（annotated tag 对象 `bd0de7eeb45290fa522bf18e61fc4b2ae72757fc`，解引用提交 `93550bb52a6216a7396d0a168a42b3a88223d811`，提交日期 2026-11-11）的线格式、编码器与解码核心、生成器与选项协议、字段约束测试源码、安全模型与构建/许可文件做原文节选和导读。五篇共 124 处节选，覆盖 45 个不同归档文件，全部节选由构建脚本从 `上游原文/nanopb-0.4.9.3/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 nanopb、protoc、CMake、SCons、C 编译器或任何依赖，未运行任何编解码、生成器或测试，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-线格式与编码基础注释.md](01-线格式与编码基础注释.md) | 22 | 4 | `pb.h` L60-L915（节选 60-78、511-553、244-315、317-370、386-404、440-447、754-831、895-915）<br>`pb_common.c` L8-L385（节选 8-120、195-244、300-385）<br>`pb_encode.h` L15-L101（节选 15-57、79-101）<br>`pb_encode.c` L93-L937（节选 93-114、137-205、253-367、427-478、521-575、582-644、684-723、840-884、886-937） |
| [02-解码核心错误路径与内存分配注释.md](02-解码核心错误路径与内存分配注释.md) | 24 | 2 | `pb_decode.h` L15-L210（节选 15-75、99-137、163-210）<br>`pb_decode.c` L69-L1835（节选 69-168、174-238、240-321、326-399、405-474、476-577、584-627、646-660、662-685、687-749、751-786、794-872、945-1082、1088-1250、1252-1325、1327-1422、1450-1522、1529-1599、1601-1689、1691-1764、1767-1835） |
| [03-生成器与字段约束注释.md](03-生成器与字段约束注释.md) | 26 | 5 | `generator/proto/nanopb.proto` L19-L211（节选 19-49、51-120、122-184、186-211）<br>`generator/nanopb_generator.py` L250-L2743（节选 250-262、590-712、714-777、789-833、989-1110、1506-1561、1608-1645、1933-1994、2053-2090、2097-2112、2159-2224、2280-2289、2294-2315、2329-2356、2368-2433、2435-2470、2576-2621、2623-2680、2682-2743）<br>`docs/reference.md` L3-L31（节选 3-31）<br>`docs/concepts.md` L156-L229（节选 156-229）<br>`docs/migration.md` L9-L23（节选 9-23） |
| [04-字段约束与测试边界注释.md](04-字段约束与测试边界注释.md) | 26 | 16 | `tests/alltypes/alltypes.options` L1-L8（节选 1-8）<br>`tests/alltypes/alltypes.proto` L25-L166（节选 25-46、60-106、131-166）<br>`tests/alltypes/encode_alltypes.c` L20-L174（节选 20-99、148-174）<br>`tests/alltypes/decode_alltypes.c` L20-L165（节选 20-28、114-165）<br>`tests/fixed_count/fixed_count.proto` L1-L38（节选 1-38）<br>`tests/fixed_count/fixed_count_unittests.c` L39-L230（节选 39-57、138-184、186-230）<br>`tests/field_size_16/alltypes.options` L1-L6（节选 1-6）<br>`tests/field_size_16/alltypes.proto` L25-L50（节选 25-50）<br>`tests/message_sizes/messages1.proto` L1-L28（节选 1-28）<br>`tests/max_depth/max_depth.proto` L1-L41（节选 1-41）<br>`tests/max_depth/max_depth.c` L39-L64（节选 39-64）<br>`tests/oneof/oneof.proto` L1-L32（节选 1-32）<br>`tests/basic_stream/decode_stream.c` L57-L86（节选 57-86）<br>`tests/callbacks/decode_callbacks.c` L10-L96（节选 10-56、58-96）<br>`tests/common_unittests/common_unittests.c` L128-L145（节选 128-145）<br>`tests/decode_unittests/decode_unittests.c` L80-L436（节选 80-108、306-348、385-407、424-436） |
| [05-安全模型示例构建与许可注释.md](05-安全模型示例构建与许可注释.md) | 26 | 19 | `docs/security.md` L17-L93（节选 17-44、45-70、71-93）<br>`docs/concepts.md` L47-L593（节选 47-129、549-593）<br>`docs/whats_new.md` L14-L162（节选 14-45、77-119、143-162）<br>`docs/index.md` L15-L72（节选 15-72）<br>`README.md` L19-L51（节选 19-51）<br>`CHANGELOG.txt` L1-L15（节选 1-15）<br>`LICENSE.txt` L1-L20（节选 1-20）<br>`CMakeLists.txt` L1-L187（节选 1-23、133-187）<br>`BUILD.bazel` L20-L152（节选 20-44、121-152）<br>`MODULE.bazel` L1-L28（节选 1-28）<br>`Package.swift` L15-L62（节选 15-62）<br>`examples/simple/simple.c` L14-L67（节选 14-67）<br>`examples/network_server/fileproto.options` L12-L16（节选 12-16）<br>`examples/network_server/fileproto.proto` L1-L19（节选 1-19）<br>`examples/network_server/server.c` L68-L115（节选 68-115）<br>`examples/network_server/client.c` L50-L105（节选 50-105）<br>`examples/using_union_messages/decode.c` L18-L54（节选 18-54）<br>`extra/nanopb.mk` L1-L40（节选 1-40）<br>`tests/Makefile` L1-L23（节选 1-23） |
| 合计 | 124 | 45 | 五篇合计覆盖 45 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件若在不同篇目重复出现（`docs/concepts.md` 同时出现在 03 与 05），按篇目分别列示，合计行的 45 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/nanopb-0.4.9.3/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-线格式与编码基础注释.md) | 第 3、4、5、6、7 章 | `pb.h` 的版本常量、嵌套深度与安全开关、字段类型位域、`pb_msgdesc_t`、bytes 结构、wire type、1/2/4/8 字描述符与错误宏；`pb_common.c` 的描述符还原、按 tag 查找与 UTF-8 校验；`pb_encode.h` 的输出流与扩展标志；`pb_encode.c` 的长度上限、数组 packed/unpacked、proto3 默认值、字段分派、标签与基础类型编码 |
| [02](02-解码核心错误路径与内存分配注释.md) | 第 5、8、9、10、11 章 | `pb_decode.h` 的输入流、解码标志与子流接口；`pb_decode.c` 的读取/EOF、varint 溢出、跳过未知字段、wire type 匹配、静态与 packed/指针/回调字段、分配溢出、默认值、主循环、定界解码、union 与递归释放、长度受限 bytes/string、子消息与 double 转 float |
| [03](03-生成器与字段约束注释.md) | 第 5、9、12 章 | `nanopb.proto` 的字段类型、容量与生成选项及 1010 扩展；`nanopb_generator.py` 的 `varint_max_size()`、`Field` 建模与结构体成员、`data_size()`/`encoded_size()`、`FIELDLIST`、自动描述符宽度阈值、头/源文件生成、64 kB/required/double 检查、选项解析与 CLI；`docs/reference.md`、`docs/concepts.md`、`docs/migration.md` 的编译选项、数据类型与 0.4.9.3 oneof 回调迁移 |
| [04](04-字段约束与测试边界注释.md) | 第 8、9、10、11、14 章 | `tests/alltypes/` 全类型选项与编解码断言；`fixed_count` 的静态与指针固定数组、计数不足/溢出错误文本与释放；`field_size_16` 描述符宽度与 64 kB/32 位边界；`message_sizes` 尺寸核算；`max_depth` 嵌套深度；`oneof`、自定义输入流、回调、UTF-8 校验、varint/repeated/packed/未知字段/消息终止/分配溢出单元测试 |
| [05](05-安全模型示例构建与许可注释.md) | 第 10、13、14、15 章 | `docs/security.md` 可信/不可信分界、六条不变量与进一步风险；`docs/concepts.md` 流规则与 framing/错误清单；`docs/whats_new.md` 新描述符格式、函数名回调、UTF-8/浮点转换；`docs/index.md` 结构/特性/限制；`README.md` 使用流程；`CHANGELOG.txt` 0.4.9.3 修复；`LICENSE.txt` 许可；CMake/Bazel/Swift 构建元数据；`examples/simple`、`network_server`、`using_union_messages`；`extra/nanopb.mk` 与 `tests/Makefile` |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口，五篇注释分别覆盖主文第 3 至 15 章的核心源码、生成器、测试、构建与许可文本；[检测映射.md](../检测映射.md) 的 C1～C9 把注释中的 tag/wire type、长度与数量上限、oneof/回调/深度、未知字段与 required、固定数量连续性、指针分配释放、流边界、生成器宽度与 0.4.9.3 修复声明转成观测方向。

## 使用说明

先读 [机制与源码拆解.md](../机制与源码拆解.md) 对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行尾 `\r` 会被去除，其余内容保持原样；因此如果需要本地复核，建议直接对 `上游原文/nanopb-0.4.9.3/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、常量值与分支描述都来自这一固定提交；阅读 [上游原文/README.md](../上游原文/README.md) 时可对照分组与体量，判断某个源文件是否完整归档。

需要特别留意归档边界与禁用行：`pb_decode.c` 的指针字段节选在含 T2 禁用词的 L661 前后断开为 L646-660 与 L662-685；`generator/nanopb_generator.py` 的 5 个含 T6 双符号分隔标记的行（L1443、L2093、L2275、L2292、L2360）均未纳入节选，相应段落分别在 L2090 之后、L2291 之前或之后断开；`docs/migration.md` 的 L428 含 T6 标记、未被节选；`generator/proto/google/protobuf/descriptor.proto` 含 6 行 T1 大写待办词，未被选入五篇注释；`tests/SConstruct` L153 含 T1 大写待办词，同样未节选。归档中两个无末尾换行文件里，`tests/oneof/oneof.proto`（589 字节、32 行）被注释 04 节选 L1-32 并覆盖到最后一行 `}`，按原始字节抽取；`examples/network_server/common.h`（175 字节、9 行）未被节选。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、9,704 字节，自身 SHA-256 为 `3ce3a7508cfd08d2bdb3302cd320c961be540db87a495347dec42878966ca45c`，首行为 `455b8cc9e7617e4bcd889a2664732215e681fc7b82ba5d5318e422bc9f03ef1c  nanopb-0.4.9.3/AUTHORS.txt`，末行为 `cb217d63051b636e0b81e09bd36ac6132d4ff01f4d1007bacfe2f97d6ab007dd  nanopb-0.4.9.3/tests/oneof/oneof.proto`；用 `sha256sum -c` 或等价工具在 `上游原文/` 下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/nanopb-0.4.9.3/` 读取 1-based 闭区间，逐行与代码块比较。本专题归档的 90 个文件均为 LF 换行、无 CR；其中 `examples/network_server/common.h` 与 `tests/oneof/oneof.proto` 原始字节无末尾换行，归档按原始字节保留，节选只涉及后者的 L1-32（到末行 `}`），比较时以 `splitlines()` 行内容为准。
3. 核对节选数量与索引：五篇导语分别声明“节选 22 处”“节选 24 处”“节选 26 处”“节选 26 处”“节选 26 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 124 处、去重覆盖 45 个归档文件。
4. 核对格式约束：每处标记行后紧接代码围栏，围栏后空行再起讲解；全部自写 Markdown 均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；全部自写文档都能在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `3ce3a750…` 与 9,704 字节；清单 90 行中的 `tests/oneof/oneof.proto` 项对应文件无末尾换行，哈希按原始字节计算；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、测试驱动或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 nanopb、protoc、Python 依赖、CMake、Bazel、SCons 或任何 C 编译器，未执行任何生成、编译、编码、解码、测试或网络探测，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-线格式与编码基础注释.md](01-线格式与编码基础注释.md)
- [02-解码核心错误路径与内存分配注释.md](02-解码核心错误路径与内存分配注释.md)
- [03-生成器与字段约束注释.md](03-生成器与字段约束注释.md)
- [04-字段约束与测试边界注释.md](04-字段约束与测试边界注释.md)
- [05-安全模型示例构建与许可注释.md](05-安全模型示例构建与许可注释.md)

<!-- kb-navigation:end -->
