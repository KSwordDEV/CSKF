# HarfBuzz 字体整形与表解析边界（HarfBuzz harfbuzz-15.2.0，固定提交归档）

本说明对应专题 [HarfBuzz 字体整形与表解析边界](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-23。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 HarfBuzz、Meson、CMake、编译器、FreeType、Graphite2、ICU、GLib、Cairo、测试驱动、模糊测试器或任何本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/harfbuzz/harfbuzz>（标签 `15.2.0`） | HarfBuzz 项目与贡献者（标签者 `Behdad Esfahbod <behdad@behdad.org>`，提交作者 `Khaled Hosny <khaled@aliftype.com>`，提交者 `Behdad Esfahbod`） | annotated 标签对象 `c2bc661cece7bfa8196d0e6e82902379e3ce321f`，解引用提交 `ed51d202cfd0c29372d3ee056eb0dc715688a410`，提交日期 2026-11-19，主题 `15.2.0` | “Old MIT” 许可（`COPYING`，42 行、1,971 字节；其他部分按其目录 `COPYING` 为准） | `上游原文/harfbuzz-15.2.0/` | 许可、核心源码/头文件与整形实现 64 个；根目录与构建元数据 8 个；官方文档与设计说明 10 个；测试、模糊测试与工具 8 个，共 90 个；合计 2,691,569 字节、83,889 行 |

已归档的 90 个文件均通过 `git -C sub_harfbuzz cat-file blob HEAD:<路径>` 读取固定提交原始字节，按原相对路径写入 `上游原文/harfbuzz-15.2.0/`，未复制工作区文件、未修改字节、未转换换行。以下按四组完整列出（行数按 Python `splitlines()` 口径）：

### 核心源码、头文件与整形实现（64 个）

| 路径（相对 `harfbuzz-15.2.0/`） | 字节 | 行数 |
| --- | ---: | ---: |
| `src/OT/Color/COLR/COLR.hh` | 113,096 | 3,404 |
| `src/OT/Layout/GPOS/GPOS.hh` | 6,982 | 218 |
| `src/OT/Layout/GSUB/GSUB.hh` | 1,445 | 59 |
| `src/OT/glyf/glyf.hh` | 22,917 | 786 |
| `src/hb-aat-layout-common.hh` | 46,459 | 1,515 |
| `src/hb-aat-layout-morx-table.hh` | 49,851 | 1,596 |
| `src/hb-aat-layout.cc` | 27,000 | 479 |
| `src/hb-blob.cc` | 21,073 | 799 |
| `src/hb-blob.hh` | 7,849 | 262 |
| `src/hb-buffer-serialize.cc` | 30,068 | 972 |
| `src/hb-buffer-verify.cc` | 13,274 | 418 |
| `src/hb-buffer.cc` | 64,367 | 2,458 |
| `src/hb-buffer.h` | 32,353 | 894 |
| `src/hb-buffer.hh` | 22,179 | 746 |
| `src/hb-common.cc` | 33,583 | 1,284 |
| `src/hb-depend.cc` | 8,158 | 251 |
| `src/hb-face.cc` | 26,750 | 1,042 |
| `src/hb-face.hh` | 3,391 | 119 |
| `src/hb-font.cc` | 102,177 | 3,675 |
| `src/hb-font.hh` | 36,309 | 1,204 |
| `src/hb-ft.cc` | 58,275 | 2,000 |
| `src/hb-graphite2.cc` | 14,881 | 488 |
| `src/hb-limits.hh` | 18,393 | 473 |
| `src/hb-machinery.hh` | 12,470 | 364 |
| `src/hb-object.hh` | 8,648 | 372 |
| `src/hb-open-file.hh` | 16,710 | 571 |
| `src/hb-open-type.hh` | 64,138 | 2,180 |
| `src/hb-ot-cmap-table.hh` | 82,181 | 2,752 |
| `src/hb-ot-hmtx-table.hh` | 17,744 | 538 |
| `src/hb-ot-kern-table.hh` | 12,879 | 438 |
| `src/hb-ot-layout-common.hh` | 205,335 | 6,660 |
| `src/hb-ot-layout-gpos-table.hh` | 3,122 | 89 |
| `src/hb-ot-layout-gsub-table.hh` | 7,593 | 207 |
| `src/hb-ot-layout-gsubgpos.hh` | 236,827 | 7,147 |
| `src/hb-ot-layout.cc` | 99,095 | 2,907 |
| `src/hb-ot-layout.hh` | 21,183 | 695 |
| `src/hb-ot-map.cc` | 13,369 | 425 |
| `src/hb-ot-math-table.hh` | 44,823 | 1,308 |
| `src/hb-ot-name-table.hh` | 1,232 | 32 |
| `src/hb-ot-shape-fallback.cc` | 20,995 | 647 |
| `src/hb-ot-shape-normalize.cc` | 15,947 | 484 |
| `src/hb-ot-shape.cc` | 40,212 | 1,348 |
| `src/hb-ot-shape.hh` | 6,178 | 209 |
| `src/hb-ot-shaper-arabic.cc` | 26,235 | 809 |
| `src/hb-ot-shaper-hangul.cc` | 14,040 | 460 |
| `src/hb-ot-shaper-hebrew.cc` | 5,816 | 211 |
| `src/hb-ot-shaper-indic.cc` | 51,875 | 1,554 |
| `src/hb-ot-shaper-khmer.cc` | 10,921 | 384 |
| `src/hb-ot-shaper-myanmar.cc` | 10,865 | 393 |
| `src/hb-ot-shaper-syllabic.cc` | 5,422 | 161 |
| `src/hb-ot-shaper-use.cc` | 15,228 | 535 |
| `src/hb-ot-var-common.hh` | 94,750 | 2,601 |
| `src/hb-repacker.hh` | 20,189 | 512 |
| `src/hb-sanitize.hh` | 13,567 | 469 |
| `src/hb-serialize.hh` | 25,770 | 869 |
| `src/hb-shape-plan.cc` | 19,148 | 654 |
| `src/hb-shape.cc` | 13,089 | 442 |
| `src/hb-subset-input.cc` | 37,526 | 1,266 |
| `src/hb-subset-plan.cc` | 36,007 | 1,152 |
| `src/hb-subset.cc` | 15,396 | 515 |
| `src/hb-ucd.cc` | 7,347 | 262 |
| `src/hb-unicode.cc` | 17,370 | 625 |
| `src/hb-unicode.hh` | 16,921 | 454 |
| `src/hb-utf.hh` | 11,246 | 489 |

### 根目录、许可与构建元数据（8 个）

| 路径（相对 `harfbuzz-15.2.0/`） | 字节 | 行数 |
| --- | ---: | ---: |
| `AUTHORS` | 201 | 14 |
| `CMakeLists.txt` | 48,539 | 1,319 |
| `COPYING` | 1,971 | 42 |
| `NEWS` | 179,749 | 4,948 |
| `README.md` | 10,192 | 220 |
| `SECURITY.md` | 862 | 20 |
| `meson.build` | 17,999 | 529 |
| `meson_options.txt` | 3,790 | 74 |

### 官方文档与设计说明（10 个）

| 路径（相对 `harfbuzz-15.2.0/`） | 字节 | 行数 |
| --- | ---: | ---: |
| `docs/repacker.md` | 15,173 | 293 |
| `docs/serializer.md` | 6,071 | 182 |
| `docs/usermanual-buffers-language-script-and-direction.xml` | 17,595 | 412 |
| `docs/usermanual-clusters.xml` | 25,759 | 701 |
| `docs/usermanual-fonts-and-faces.xml` | 22,870 | 532 |
| `docs/usermanual-integration.xml` | 30,546 | 652 |
| `docs/usermanual-object-model.xml` | 11,126 | 270 |
| `docs/usermanual-opentype-features.xml` | 15,450 | 336 |
| `docs/usermanual-shaping-concepts.xml` | 13,287 | 368 |
| `docs/usermanual-what-is-harfbuzz.xml` | 17,627 | 437 |

### 测试、模糊测试与工具（8 个）

| 路径（相对 `harfbuzz-15.2.0/`） | 字节 | 行数 |
| --- | ---: | ---: |
| `test/fuzzing/README.md` | 1,076 | 29 |
| `test/fuzzing/hb-fuzzer.hh` | 2,493 | 115 |
| `test/fuzzing/hb-repacker-fuzzer.cc` | 3,855 | 145 |
| `test/fuzzing/hb-shape-fuzzer.cc` | 1,355 | 44 |
| `test/fuzzing/hb-subset-fuzzer.cc` | 9,431 | 360 |
| `util/hb-info.cc` | 40,174 | 1,431 |
| `util/hb-shape.cc` | 1,622 | 44 |
| `util/hb-subset.cc` | 32,517 | 1,040 |

90 个文件中无空文件、无 CR 字节、无大小不小于 5 MB 的文件、全部为合法 UTF-8、全部以 LF 结尾，因此无末尾换行清单为空（0 个）；单文件最大为 `src/hb-ot-layout-gsubgpos.hh`（236,827 字节、7,147 行）。逐文件哈希见专题内 [上游原文/SHA256SUMS.txt](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/上游原文/SHA256SUMS.txt)，详细选取说明见 [上游原文/README.md](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/上游原文/README.md)。

## 二、仅登记来源、未复制全文的来源

固定提交对象树共 4,201 个树条目，专题归档 90 个，其余 4,111 个路径仅登记、未复制全文、未逐文件核对。按顶层目录分布如下（未选数量）：

| 目录 | 全部条目 | 已归档 | 未选（仅登记） |
| --- | ---: | ---: | ---: |
| `src` | 589 | 64 | 525 |
| `根目录` | 26 | 8 | 18 |
| `docs` | 33 | 10 | 23 |
| `test` | 3389 | 5 | 3384 |
| `util` | 93 | 3 | 90 |
| `perf` | 27 | 0 | 27 |
| `subprojects` | 16 | 0 | 16 |
| `.github` | 18 | 0 | 18 |
| `.ci` | 10 | 0 | 10 |
| 合计 | 4,201 | 90 | 4,111 |

未选路径包括：`src` 其余 525 个（如图形重打包图结构、名字表实现、CFF/CFF2 与多种表实现、GPU/光栅/矢量绘制实现、部分脚本整形器与回退实现）；`test` 其余 3,384 个（测试字体、测试用例、期望输出、语料库与测试脚本）；`docs` 其余 23 个（API 参考生成文件、构建文档模板与图片资源）；`util` 其余 90 个（工具选项解析、输出消费者与批处理框架）；根目录其余 18 个（CI 徽章图片、配置文件、子项目与其它构建脚本）；`perf` 27 个（性能基准脚本与字体）；`subprojects` 16 个（子项目包装定义）；`.github` 18 个（工作流与模板）；`.ci` 10 个（持续集成脚本）。其中 1 个符号链接（模式 `120000`）未纳入；另有含 CR、空文件或超限的候选未纳入。

仅登记、未复制也未访问的外部项目与规范来源：

- OpenType 规范与脚本整形模型文档：`README.md`、`docs/usermanual-what-is-harfbuzz.xml`、`docs/usermanual-shaping-concepts.xml`、`src/OT/Layout/GPOS/GPOS.hh`、`src/OT/Layout/GSUB/GSUB.hh` 等文件指向 Microsoft OpenType 规范与脚本整形说明；本专题仅按归档文件内的引用文字登记，未联网访问规范页面。
- 可选集成与依赖项目：FreeType（`src/hb-ft.cc`、`meson.build` 最低 `>= 20.0.14`）、Graphite2（`src/hb-graphite2.cc`、`meson.build` 最低 `>= 1.2.0`）、ICU（最低 `>= 49.0`）、GLib（最低 `>= 2.30.0`）、Cairo（最低 `>= 1.10.0`）、Chafa（最低 `>= 1.6.0`）、HarfRust、kb_text_shape 与 WASM 后端选项，以及 `meson_options.txt` 中的可选依赖；这些项目源码不在 90 文件归档内，未检出、未安装、未调用。
- 仅登记的外部链接：`README.md` 中的在线演练站点与项目徽章、`docs/usermanual-integration.xml` 与 `docs/usermanual-fonts-and-faces.xml` 提到的 Pango、Android、Qt、Python 绑定等平台组件、`docs/repacker.md` 中的 OpenType 规范链接、`src/hb-shaper-syllabic.cc` 等源码注释中的上游问题编号链接；未访问任何外部网页或问题跟踪页。

## 三、取得方式与校验

1. 取得方式：读取父级预先浅克隆的只读仓库 `sub_harfbuzz`，用 `git -C sub_harfbuzz cat-file -t refs/tags/15.2.0` 确认标签类型为 annotated tag，用 `git -C sub_harfbuzz cat-file -p refs/tags/15.2.0` 读取标签对象，用 `git -C sub_harfbuzz log -1` 核对解引用提交，用 `git -C sub_harfbuzz ls-tree -r -z --long HEAD` 扫描对象树，用 `git -C sub_harfbuzz cat-file blob HEAD:<路径>` 逐文件读取原始字节。未重新克隆，未在 `repo` 内执行任何 git 写操作，未修改 `sub_harfbuzz`。
2. 标签元数据：标签 `15.2.0` 为 annotated tag，标签对象 `c2bc661cece7bfa8196d0e6e82902379e3ce321f`，标签者 `Behdad Esfahbod <behdad@behdad.org>`，标签时间戳 `1795129592 -0600`（`2026-11-19T17:06:32-06:00`，UTC `2026-11-19T23:06:32+00:00`），标签消息首行 `15.2.0` 并附发布说明与 PGP 签名块（签名未验证）；解引用提交 `ed51d202cfd0c29372d3ee056eb0dc715688a410`，作者 `Khaled Hosny <khaled@aliftype.com>`（作者时间 `2026-11-20T00:36:03+02:00`，时间戳 `1795127763`），提交者 `Behdad Esfahbod <behdad@behdad.org>`（提交时间 `2026-11-19T17:05:21-06:00`，时间戳 `1795129521`），提交主题 `15.2.0`，提交日期 2026-11-19，取得日期 2026-12-23。
3. 版本与许可：`meson.build` 第 3 行声明 `version: '15.2.0'`，第 21–28 行计算版本整数与 libtool 版本信息；`NEWS` 第 1–2 行记录 `Overview of changes leading to 15.2.0` 与 `Friday, November 20, 2026`；`COPYING`（42 行、1,971 字节）第 1 行声明 “Old MIT” 许可并列出多行版权清单、许可正文与两段免责声明。
4. 哈希清单：`上游原文/SHA256SUMS.txt` 共 90 行、9,386 字节，自身 SHA-256 为 `b18a5b7fceb981f664b3193934274f987513e6a84dcdebea1500de4fd61ee3c2`，首行为 `19bfe8f5ed100636cd24ab0c90a3f71c21d8b02d9ba00719447a0faab364d49f  harfbuzz-15.2.0/AUTHORS`，末行为 `ce9da919780e80c77bceba1db61e907af2067c84f68640275245a7979feecba3  harfbuzz-15.2.0/util/hb-subset.cc`；每行格式为 `<64 位小写 sha256>  harfbuzz-15.2.0/<path>`（两个空格），按路径码点升序，UTF-8 无 BOM、LF、末尾换行，不包含 `上游原文/README.md` 与自身。生成后对 90 个归档文件重新计算并逐项比对，90 项全部一致。
5. 归档体量与特征：90 个文件合计 2,691,569 字节、83,889 行；分组为源码/头文件/整形实现 64 个（2,160,239 字节、69,332 行）、根目录/许可/构建元数据 8 个（263,303 字节、7,166 行）、官方文档与设计说明 10 个（175,504 字节、4,183 行）、测试/模糊测试/工具 8 个（92,523 字节、3,208 行）；无 CR、非空、小于 5 MB、合法 UTF-8、全部以 LF 结尾，无末尾换行文件 0 个、非 UTF-8 文件 0 个；单文件最大 `src/hb-ot-layout-gsubgpos.hh`（236,827 字节、7,147 行）。
6. 标记词位置：归档中 24 个文件共 59 处含上游自带的标记或注释词（专题自写文档禁用语汇），逐行位置登记于专题 [上游原文/README.md](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/上游原文/README.md) 的“标记词与禁用语汇说明”一节及本说明第五节；五篇注释节选区间均已避开这些行。

## 四、未执行声明

- 未安装：未安装 HarfBuzz、Meson、Ninja、CMake、C/C++ 编译器、pkg-config、FreeType、Graphite2、ICU、GLib、Cairo、Chafa、Python 绑定、测试驱动或模糊测试器；本机 Python 仅用于读取归档文本、哈希校验与自写 Markdown 文本生成/自检，不参与被分析系统的运行。
- 未编译：未执行 `meson setup`、`meson compile`、`ninja`、`cmake`、`make` 或任何配置与构建命令，未生成目标文件、库、可执行文件或工具。
- 未执行：未运行 `hb-shape`、`hb-subset`、`hb-info`、HarfBuzz 库、任何整形/子集化/重打包/实例化/绘图函数、测试程序、模糊测试器或基准脚本；未执行任何字形整形、OpenType 表解析、AAT/Graphite 整形、子集化、序列化、重打包、依赖闭包或查询操作。
- 未实测：未在本地复现任何默认值、工作预算、递归深度、表清洗结果、字体样本行为、`NEWS` 发布声明、PGP 签名或平台差异；全部机制结论来自源码静态阅读与推演，结论未执行、未实测。
- 无网络探测：未执行网络请求、端口探测、网页抓取或外部服务访问；仅登记上游仓库地址和文档中出现的链接，未打开它们。

## 五、已知缺口

- **未归档文件造成的缺口**：未选的 4,111 个路径未复制、未逐文件核对。`src` 其余 525 个未归档，导致 `src/graph/graph.hh` 等重打包图算法实现、`src/OT/name/name.hh`（仅有 32 行的 `src/hb-ot-name-table.hh` 包装包含它）、CFF/CFF2 细节、光栅/矢量/GPU 绘制实现、部分脚本整形器与回退实现无法逐行核对；重打包流程只能按 `src/hb-repacker.hh` 与 `docs/repacker.md` 描述，名字表只能确认包装包含关系。`test` 其余 3,384 个测试字体、用例与期望输出未归档，字体样本的实际整形结果与测试覆盖无法复核；`docs` 其余 23 个 API 参考与文档模板未归档；`util` 其余 90 个工具参数解析与批处理实现未归档，`util/hb-shape.cc`、`util/hb-subset.cc`、`util/hb-info.cc` 只能按主入口与节选片段说明；根目录其余 18 个、`perf` 27 个、`subprojects` 16 个、`.github` 18 个、`.ci` 10 个未归档，构建矩阵、测试语料、性能脚本与子项目定义未核对。
- **符号链接、空文件与边界候选**：对象树有 1 个符号链接未归档；3 个空文件与含 CR/无末尾换行/非 UTF-8 的候选未纳入；满足无 CR、非空、小于 5 MB 的 1,868 个候选中，348 个无末尾换行、323 个非合法 UTF-8（可重叠）均未纳入，因此这些文件的原始内容、换行形态与编码问题未在专题中逐项分析。
- **外部依赖与子项目缺口**：`subprojects` 仅 16 个包装/配置文件，未归档任何第三方库源码；Graphite2、FreeType、ICU、GLib、Cairo、Chafa、HarfRust、kb_text_shape 与 WASM 后端均未检出、未安装，相关集成边界只按 `src/hb-graphite2.cc`、`src/hb-ft.cc`、`meson.build`、`meson_options.txt`、`CMakeLists.txt` 与文档描述；`src/hb-graphite2.cc` 中 `gr_make_face_with_ops`、`gr_face_preloadAll` 等外部接口的行为、`src/hb-ft.cc` 对 FreeType 的调用结果均未运行核对。
- **标记词与非 UTF-8/换行边界**：归档中 24 个文件、59 处上游标记词行如下（不写出原词，保持原始字节）：`docs/usermanual-integration.xml` 第 432 行；`src/OT/Color/COLR/COLR.hh` 第 2246 行；`src/hb-aat-layout-morx-table.hh` 第 539、847、876、1216 行；`src/hb-blob.cc` 第 219、237、257 行；`src/hb-buffer-serialize.cc` 第 313、446、464、559、579 行；`src/hb-buffer.cc` 第 756 行；`src/hb-font.cc` 第 3166 行；`src/hb-ft.cc` 第 71 行；`src/hb-graphite2.cc` 第 256 行；`src/hb-open-type.hh` 第 142、495、617、793、960 行；`src/hb-ot-cmap-table.hh` 第 660 行；`src/hb-ot-hmtx-table.hh` 第 217、423 行；`src/hb-ot-layout-common.hh` 第 48、1704、1705、2618、3766、3780 行；`src/hb-ot-layout-gpos-table.hh` 第 38 行；`src/hb-ot-layout-gsub-table.hh` 第 38 行；`src/hb-ot-layout-gsubgpos.hh` 第 2936、4373、5925 行；`src/hb-ot-layout.cc` 第 1176、2461、2598、2601 行；`src/hb-ot-shape.cc` 第 634、1270 行；`src/hb-ot-var-common.hh` 第 1559、1832 行；`src/hb-repacker.hh` 第 79、116、117、119、151、327、330、345、421 行；`src/hb-shape.cc` 第 268 行；`src/hb-subset-plan.cc` 第 225 行；`test/fuzzing/hb-repacker-fuzzer.cc` 第 29、90 行；`util/hb-subset.cc` 第 396 行。五篇注释节选均已避开；全部 90 个归档文件为合法 UTF-8 且以 LF 结尾，非 UTF-8 文件 0 个、无末尾换行文件 0 个。
- **版本与发布声明缺口**：本专题只固定 15.2.0 一个提交，未检出历史，不能对 15.2.0 的修复项、性能声明、API 变更或旧版本做 diff 或逐条验证；`NEWS`、`README.md`、`SECURITY.md`、`docs/` 手册、`meson.build`、`CMakeLists.txt` 中的行为声明、版本号、最低依赖版本、平台支持列表、默认构建选项与安全响应目标均属上游静态文本，未在本地构建或复测；标签对象附带的 PGP 签名未验证。
- **源码层面的静态边界与差异（专题保留差异并以源码为准）**：
  - `src/hb-limits.hh` 中的整形、清洗、渲染与子集化预算均为编译期宏默认值，`hb_buffer_t::enter()` 按输入长度重新计算 `max_len`/`max_ops`，而 `hb_buffer_set_max_len`/`hb_buffer_set_max_ops` 可在缓冲区层覆盖；本专题仅按源码文本说明优先级，未运行验证任何预算触发路径。
  - `src/hb-ot-name-table.hh` 只有 32 行并仅包含未归档的 `OT/name/name.hh`，名字表编码、语言标签与名称记录解析无法从归档原文确认；`src/hb-ot-name-table.hh` 列在源码组仅用于说明包装包含关系，不构成名字表实现证据。
  - `src/hb-repacker.hh` 中重打包循环的上限宏（`HB_REPACKER_MAX_ITERATIONS` 500、`HB_REPACKER_MAX_VERTICES` 800000、`HB_REPACKER_MAX_SPACES` 8000）位于 `src/hb-limits.hh`，但图结构、拓扑排序、空间隔离与溢出记录实现位于未归档的 `src/graph/`，因此重打包算法的完整行为只能按 `hb-repacker.hh` 与 `docs/repacker.md` 概述，不能逐行确认。
  - 复杂脚本整形器（Arabic/Indic/Khmer/Myanmar/USE/Hebrew/Hangul/Syllabic）与 AAT/Graphite2/FreeType 路径的完整状态机与字体交互只在归档节选与主文所引行号范围内确认；其余分支、脚本配置表与特征列表未逐行核对。
  - 所有运行时结果、性能差异、异常字体行为、分配失败处理、内存占用与跨平台差异（32 位、大小端、无内建 Unicode 函数、禁用 AAT/GPOS/GSUB/变体/彩色等宏组合）均按条件编译与源码分支静态推演，未编译或运行验证。

相关文档：[专题 README](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/README.md)、[机制与源码拆解](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/机制与源码拆解.md)、[检测映射](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/检测映射.md)、[拆解注释索引](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/拆解注释/README.md)、[上游原文 README](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/上游原文/README.md)、[SHA256SUMS.txt](../../../Web安全/编码与解析/HarfBuzz字体整形与表解析边界/上游原文/SHA256SUMS.txt)。
