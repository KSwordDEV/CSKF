# 拆解注释索引：HarfBuzz 字体整形与表解析边界

本目录包含五篇逐段拆解注释，对 HarfBuzz 标签 `15.2.0`（annotated tag 对象 `c2bc661cece7bfa8196d0e6e82902379e3ce321f`，解引用提交 `ed51d202cfd0c29372d3ee056eb0dc715688a410`，提交日期 2026-11-19）的对象模型与缓冲区、清洗与 OpenType 表解析、整形管线与复杂脚本、子集化与序列化重打包、构建与文档测试工具做原文节选和导读。五篇共 128 处节选，覆盖 81 个归档文件，全部节选由生成脚本从 `上游原文/harfbuzz-15.2.0/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 HarfBuzz、Meson、CMake、编译器或任何依赖，未运行任何整形、子集化、测试或模糊命令，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | ---: | ---: | --- |
| [01-对象模型缓冲区与输入处理注释.md](01-对象模型缓冲区与输入处理注释.md) | 25 | 12 | `src/hb-limits.hh` L31-L136（节选 31-53、56-105、114-136）<br>`src/hb-object.hh` L250-L273（节选 250-273）<br>`src/hb-blob.cc` L106-L506（节选 106-140、168-187、472-506）<br>`src/hb-face.hh` L47-L102（节选 47-102）<br>`src/hb-face.cc` L184-L781（节选 184-201、243-262、742-781）<br>`src/hb-font.hh` L111-L140（节选 111-140）<br>`src/hb-font.cc` L2159-L3142（节选 2159-2188、2220-2264、2456-2479、3097-3142）<br>`src/hb-buffer.hh` L70-L124（节选 70-124）<br>`src/hb-buffer.cc` L159-L1943（节选 159-204、326-347、1850-1890、1891-1943）<br>`src/hb-utf.hh` L41-L319（节选 41-80、290-319）<br>`src/hb-unicode.cc` L151-L169（节选 151-169）<br>`src/hb-common.cc` L59-L76（节选 59-76） |
| [02-表解析清洗与OpenType布局注释.md](02-表解析清洗与OpenType布局注释.md) | 26 | 16 | `src/hb-sanitize.hh` L106-L434（节选 106-117、221-243、257-288、400-434）<br>`src/hb-open-type.hh` L522-L580（节选 522-543、562-580）<br>`src/hb-open-file.hh` L80-L315（节选 80-111、160-204、271-315）<br>`src/hb-ot-cmap-table.hh` L895-L949（节选 895-949）<br>`src/hb-ot-layout-common.hh` L1274-L1332（节选 1274-1332）<br>`src/hb-ot-layout-gsubgpos.hh` L1234-L7054（节选 1234-1286、2032-2075、2857-2905、7020-7054）<br>`src/OT/Layout/GPOS/GPOS.hh` L15-L51（节选 15-51）<br>`src/OT/Layout/GSUB/GSUB.hh` L28-L59（节选 28-59）<br>`src/OT/glyf/glyf.hh` L204-L260（节选 204-260）<br>`src/hb-ot-hmtx-table.hh` L263-L310（节选 263-310）<br>`src/hb-ot-kern-table.hh` L45-L88（节选 45-88）<br>`src/hb-ot-math-table.hh` L123-L140（节选 123-140）<br>`src/hb-ot-layout.cc` L2030-L2130（节选 2030-2075、2090-2130）<br>`src/hb-ot-layout-gsub-table.hh` L41-L59（节选 41-59）<br>`src/hb-ot-layout-gpos-table.hh` L41-L54（节选 41-54）<br>`src/hb-ot-name-table.hh` L27-L32（节选 27-32） |
| [03-整形管线复杂文字与AAT注释.md](03-整形管线复杂文字与AAT注释.md) | 28 | 21 | `src/hb-shape.cc` L127-L152（节选 127-152）<br>`src/hb-shape-plan.cc` L250-L303（节选 250-303）<br>`src/hb-ot-shape.cc` L134-L1203（节选 134-183、884-903、906-935、1031-1075、1173-1203）<br>`src/hb-ot-map.cc` L200-L245（节选 200-245）<br>`src/hb-ot-shape-normalize.cc` L39-L312（节选 39-73、288-312）<br>`src/hb-ot-shaper-arabic.cc` L212-L339（节选 212-236、302-339）<br>`src/hb-ot-shaper-indic.cc` L174-L187（节选 174-187）<br>`src/hb-ot-shaper-khmer.cc` L237-L271（节选 237-271）<br>`src/hb-ot-shaper-myanmar.cc` L182-L225（节选 182-225）<br>`src/hb-ot-shaper-use.cc` L189-L210（节选 189-210）<br>`src/hb-ot-shaper-hebrew.cc` L35-L84（节选 35-84）<br>`src/hb-ot-shaper-hangul.cc` L144-L195（节选 144-195）<br>`src/hb-ot-shaper-syllabic.cc` L102-L124（节选 102-124）<br>`src/hb-aat-layout.cc` L285-L328（节选 285-328）<br>`src/hb-aat-layout-morx-table.hh` L1327-L1365（节选 1327-1365）<br>`src/hb-aat-layout-common.hh` L111-L155（节选 111-155）<br>`src/hb-graphite2.cc` L113-L137（节选 113-137）<br>`src/hb-ot-var-common.hh` L113-L1164（节选 113-160、1142-1164）<br>`src/OT/Color/COLR/COLR.hh` L84-L113（节选 84-113）<br>`src/hb-ft.cc` L522-L560（节选 522-560）<br>`src/hb-ot-shape-fallback.cc` L211-L254（节选 211-254） |
| [04-子集化序列化与重打包注释.md](04-子集化序列化与重打包注释.md) | 25 | 10 | `src/hb-subset-input.cc` L41-L1044（节选 41-60、409-419、1016-1044）<br>`src/hb-subset.cc` L54-L515（节选 54-64、221-239、309-366、470-515）<br>`src/hb-subset-plan.cc` L412-L549（节选 412-428、453-510、511-549）<br>`src/hb-serialize.hh` L45-L632（节选 45-63、234-245、320-358、607-632）<br>`src/hb-repacker.hh` L84-L242（节选 84-95、120-150、191-242）<br>`src/hb-depend.cc` L64-L98（节选 64-98）<br>`docs/repacker.md` L1-L32（节选 1-32）<br>`docs/serializer.md` L33-L100（节选 33-60、79-100）<br>`src/hb-buffer-serialize.cc` L34-L310（节选 34-126、273-310）<br>`src/hb-buffer-verify.cc` L63-L130（节选 63-81、89-130） |
| [05-构建文档模糊测试与工具注释.md](05-构建文档模糊测试与工具注释.md) | 24 | 22 | `COPYING` L1-L30（节选 1-30）<br>`meson.build` L1-L32（节选 1-32）<br>`meson_options.txt` L14-L70（节选 14-45、56-70）<br>`CMakeLists.txt` L35-L62（节选 35-62）<br>`README.md` L17-L45（节选 17-45）<br>`NEWS` L1-L30（节选 1-30）<br>`SECURITY.md` L1-L20（节选 1-20）<br>`docs/usermanual-what-is-harfbuzz.xml` L7-L36（节选 7-36）<br>`docs/usermanual-object-model.xml` L7-L40（节选 7-40）<br>`docs/usermanual-clusters.xml` L12-L43（节选 12-43）<br>`docs/usermanual-shaping-concepts.xml` L39-L77（节选 39-77）<br>`docs/usermanual-buffers-language-script-and-direction.xml` L166-L195（节选 166-195）<br>`docs/usermanual-fonts-and-faces.xml` L28-L52（节选 28-52）<br>`docs/usermanual-opentype-features.xml` L7-L40（节选 7-40）<br>`docs/usermanual-integration.xml` L7-L30（节选 7-30）<br>`test/fuzzing/README.md` L1-L29（节选 1-29）<br>`test/fuzzing/hb-fuzzer.hh` L28-L60（节选 28-60）<br>`test/fuzzing/hb-shape-fuzzer.cc` L7-L40（节选 7-40）<br>`test/fuzzing/hb-subset-fuzzer.cc` L15-L130（节选 15-48、84-130）<br>`util/hb-shape.cc` L35-L44（节选 35-44）<br>`util/hb-subset.cc` L118-L140（节选 118-140）<br>`util/hb-info.cc` L460-L490（节选 460-490） |
| 合计 | 128 | 81 | 五篇合计覆盖 81 个不同归档文件 |

上表“覆盖文件与行号范围”先给出该文件在本篇中涉及的最小到最大行号，再在括号内列出具体节选闭区间；同一文件只在本篇内合并统计，合计行的 81 为五篇去重后的文件数。节选数量与每篇导语“节选 N 处”一致。所有行号均相对归档根目录 `上游原文/harfbuzz-15.2.0/`，不是相对专题目录；需要核对原文时可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-对象模型缓冲区与输入处理注释.md) | 第 3 章 | `hb-limits.hh` 默认限额与递归/上下文上限；`hb-object.hh` 引用计数与不可变标志；`hb-blob.cc` 创建、子块、写时复制；`hb-face.hh`/`hb-face.cc` 表回调、整文件清洗与重建整块；`hb-font.hh`/`hb-font.cc` 父子链、合成参数与变体坐标；`hb-buffer.hh`/`hb-buffer.cc` 容量、预算、UTF 追加与上下文；`hb-utf.hh` UTF-8/UTF-32 校验；`hb-unicode.cc` 默认函数选择；`hb-common.cc` 标签归一化 |
| [02](02-表解析清洗与OpenType布局注释.md) | 第 4、5、10 章 | `hb-sanitize.hh` 清洗预算、范围检查与失败返回空 blob；`hb-open-type.hh` 偏移与数组；`hb-open-file.hh` sfnt/TTC 目录、校验和与版本兼容；`hb-ot-cmap-table.hh` 分组映射裁剪；`hb-ot-layout-common.hh` LookupFlag 与 props；`hb-ot-layout-gsubgpos.hh` 递归、输入匹配、apply_lookup 与懒加载加速器；GPOS/GSUB 包装；`glyf`/`hmtx`/`kern`/`MATH` 表解析与清洗；`hb-ot-layout.cc` 应用循环与摘要交集；名字表包装边界 |
| [03](03-整形管线复杂文字与AAT注释.md) | 第 6、7、8、9、10、11 章 | `hb-shape.cc` 计划缓存与 VERIFY；`hb-shape-plan.cc` 计划键与失败清理；`hb-ot-shape.cc` 表优先级、默认替换、morx/GSUB 分支、定位阶段与主管线顺序；归一化算法目标与模式；`hb-ot-map.cc` 特性合并；Arabic/Indic/Khmer/Myanmar/USE/Hebrew/Hangul/Syllabic 整形器；AAT 替换上下文与 morx 链；Graphite2 面创建；变体元组标量；COLR 绘制上下文；FreeType 前进量；回退标记定位 |
| [04](04-子集化序列化与重打包注释.md) | 第 12、13、14 章 | 子集化输入默认丢弃表与 keep_everything；支持范围与 GID 保留说明；表选择与依赖执行循环；复合字形/逐表闭包与字节预算；CFF seac；序列化错误位、起止、链接解析；重打包预拆分、扩展提升估算与空间隔离；依赖图构建；`docs/repacker.md` 与 `docs/serializer.md`；缓冲区 JSON/text 序列化与 VERIFY 校验；子集化标志选项表 |
| [05](05-构建文档模糊测试与工具注释.md) | 第 2、14、15 章 | `COPYING` Old MIT 许可；`meson.build` 版本与依赖；`meson_options.txt` 与 `CMakeLists.txt` 默认选项；`README.md` 组件定位；`NEWS` 15.2.0 发布说明；`SECURITY.md` 报告策略；八篇官方手册节选；模糊测试构建说明、输入分配状态与操作码、整形/子集模糊器；`hb-shape`/`hb-subset`/`hb-info` 工具入口 |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口，五篇注释覆盖主文第 3 至 15 章的核心源码、官方文档、模糊测试与工具；[检测映射.md](../检测映射.md) 的 C1～C9 则把这些机制转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码并阅读下方讲解。每处节选的标记行与代码围栏之间没有空行，代码块由生成脚本从归档原文按闭区间逐行抽取，未改动任何字符；归档 90 个文件均为合法 UTF-8、LF 换行且以 LF 结尾，全部节选逐行与归档一致。若要本地复核，请直接对 `上游原文/harfbuzz-15.2.0/` 对应文件取相同闭区间比较，不要用编辑器格式化后的文本比较。

归档边界方面：`src/hb-ot-name-table.hh` 只有 32 行，仅为包含未归档 `OT/name/name.hh` 的包装；`src/graph/` 等 525 个未归档源码导致重打包图算法细节只能按 `hb-repacker.hh` 与 `docs/repacker.md` 说明；`util/` 其余 90 个文件未归档，因此工具节选只覆盖入口与查询片段。归档中有 24 个文件共 59 处上游自带的标记词或注释词，属于本专题自写文档的禁用语汇，五篇节选的区间均已避开对应行，讲解中也未写出原词；逐文件行号登记在 [上游原文/README.md](../上游原文/README.md) 与[来源说明](../../../../参考资料/来源说明/红队与对抗/HarfBuzz字体整形与表解析边界.md)。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、9,386 字节，自身 SHA-256 为 `b18a5b7fceb981f664b3193934274f987513e6a84dcdebea1500de4fd61ee3c2`，首行为 `harfbuzz-15.2.0/AUTHORS`，末行为 `harfbuzz-15.2.0/util/hb-subset.cc`；在 `上游原文/` 目录下用 `sha256sum -c` 或等价只读工具校验 90 个路径应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/harfbuzz-15.2.0/` 读取 1-based 闭区间，逐行与代码围栏内文本比较；归档为 LF 换行、无 CR，且全部以 LF 结尾，无需去除行尾字符。
3. 核对节选数量与索引：五篇导语的节选数分别为 25、26、28、25、24 处（各篇导语均写明“节选 N 处”），应能在各篇数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表节选数列一致；合计应为 128 处、去重覆盖 81 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏结束后空一行再写讲解；自写 Markdown 均为 UTF-8 无 BOM、LF 换行、末尾换行，不含零宽字符，不含任务定义的禁用字面量；所有自写文档均出现“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，应为 `b18a5b7fceb981f664b3193934274f987513e6a84dcdebea1500de4fd61ee3c2` 与 9,386 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 HarfBuzz、Meson、CMake、编译器或任何依赖，未执行任何整形、子集化、重打包、测试或模糊命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-对象模型缓冲区与输入处理注释.md](01-对象模型缓冲区与输入处理注释.md)
- [02-表解析清洗与OpenType布局注释.md](02-表解析清洗与OpenType布局注释.md)
- [03-整形管线复杂文字与AAT注释.md](03-整形管线复杂文字与AAT注释.md)
- [04-子集化序列化与重打包注释.md](04-子集化序列化与重打包注释.md)
- [05-构建文档模糊测试与工具注释.md](05-构建文档模糊测试与工具注释.md)

<!-- kb-navigation:end -->
