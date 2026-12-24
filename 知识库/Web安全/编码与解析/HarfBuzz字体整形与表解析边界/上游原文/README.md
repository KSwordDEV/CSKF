# 上游原文说明：HarfBuzz 15.2.0

本说明记录专题 [HarfBuzz 字体整形与表解析边界](../README.md) 归档的上游来源、固定版本元数据、选取与排除范围、分组体量、校验文件、完整文件清单、上游标记词位置与复验方法。本说明与全部归档文件均来自静态阅读与本地哈希核对，未安装、未编译、未执行、未实测 HarfBuzz、Meson、CMake、编译器、FreeType、Graphite2、ICU、GLib、Cairo、测试驱动或任何模糊测试器。

## 固定版本与许可

| 项目 | 核对结果 |
| --- | --- |
| 上游仓库 | <https://github.com/harfbuzz/harfbuzz> |
| 固定标签 | `15.2.0`（annotated tag，非轻量标签） |
| 标签对象 | `c2bc661cece7bfa8196d0e6e82902379e3ce321f` |
| 解引用提交 | `ed51d202cfd0c29372d3ee056eb0dc715688a410` |
| 标签者 | `Behdad Esfahbod <behdad@behdad.org>` |
| 标签时间 | 时间戳 `1795129592 -0600`，即 `2026-11-19T17:06:32-06:00`（UTC `2026-11-19T23:06:32+00:00`） |
| 标签消息 | 首行为 `15.2.0`，随后为 15.2.0 发布说明（Performance and hardening、New features、Shaping、Script-specific shaping、AAT shaping、Other shapers and font functions、Core library、Subsetting、Rendering libraries、Tools, documentation, and build、New API 等小节），末尾附 PGP 签名块 |
| 提交 | `ed51d202cfd0c29372d3ee056eb0dc715688a410` |
| 提交作者 | `Khaled Hosny <khaled@aliftype.com>`，作者时间 `2026-11-20T00:36:03+02:00`（时间戳 `1795127763`，UTC `2026-11-19T22:36:03Z`） |
| 提交者 | `Behdad Esfahbod <behdad@behdad.org>`，提交时间 `2026-11-19T17:05:21-06:00`（时间戳 `1795129521`，UTC `2026-11-19T23:05:21Z`） |
| 提交主题 | `15.2.0` |
| 提交日期 | 2026-11-19（提交时区）；取得日期 2026-12-23 |
| 版本声明 | `meson.build` 第 3 行 `version: '15.2.0'`；第 21–28 行按 `60000 + major*100 + minor*10 + micro` 计算版本整数与 libtool 版本信息；`NEWS` 第 1–2 行为 `Overview of changes leading to 15.2.0` 与 `Friday, November 20, 2026`；`README.md` 第 17–24 行声明其定位为文本整形引擎与字体平台 |
| 许可 | `COPYING`（42 行、1,971 字节）第 1 行声明采用所谓 “Old MIT” 许可，第 5–21 行列版权清单，第 26 行起为许可正文与两段免责声明；其他适用不同许可的部分以各子目录 `COPYING` 为准；归档源码文件头部亦带版权与许可声明 |

标签与提交对象由 `git -C sub_harfbuzz cat-file -p refs/tags/15.2.0`、`git -C sub_harfbuzz log -1 --format=... 15.2.0^{commit}` 只读核对；标签 PGP 签名未验证，发布说明正文未逐项在本地复现。

## 选取与排除

固定提交对象树经 `git ls-tree -r -z --long HEAD` 只读扫描，共 **4,201** 个树条目，全部为 blob（无 gitlink 或其它类型）：普通文件模式 `100644` 4,141 个、可执行模式 `100755` 59 个、符号链接模式 `120000` 1 个。全部条目原始字节经 `git cat-file --batch` 读取后统计：含 CR 字节 2,330 个、空文件 3 个、大小不小于 5 MB 的 0 个、原始字节无末尾换行 2,667 个、非合法 UTF-8 2,651 个；满足无 CR、非空、小于 5 MB 的候选为 **1,868** 个，其中无末尾换行 348 个、非合法 UTF-8 323 个（两项可重叠）。本专题进一步要求所选文件为合法 UTF-8 并以 LF 结尾，上述 348 个与 323 个边界候选未纳入归档。

专题从中选取许可、核心源码/头文件、官方文档、测试模糊与工具共 **90** 个文件；全部通过 `git -C sub_harfbuzz cat-file blob HEAD:<路径>` 读取原始字节并按原相对路径写入 `上游原文/harfbuzz-15.2.0/`，未复制工作区文件、未做换行转换或任何字节修改。90 个归档文件均无 CR 字节、非空、小于 5 MB、为合法 UTF-8，并且全部以 LF 结尾；无空文件，无非 UTF-8 文件。未选的 4,111 条路径未复制。

按顶层目录统计（全部条目 / 已归档 / 未选）：

| 目录 | 全部条目 | 已归档 | 未选 |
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

未选路径包含 1 个符号链接与含 CR、空、无末尾换行、非 UTF-8 的候选，以及不属于本专题核心议题的测试语料、CI、性能脚本与子项目元数据。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 核心源码、头文件与整形实现 | 64 | 2,160,239 | 69,332 |
| 根目录、许可与构建元数据 | 8 | 263,303 | 7,166 |
| 官方文档与设计说明 | 10 | 175,504 | 4,183 |
| 测试、模糊测试与工具 | 8 | 92,523 | 3,208 |
| 合计 | 90 | 2,691,569 | 83,889 |

单文件最大为 `src/hb-ot-layout-gsubgpos.hh`，236,827 字节、7,147 行；全部文件字节合计 2,691,569，行数合计 83,889（行数按 Python `splitlines()` 口径）。90 个归档文件全部以 LF 结尾，**无末尾换行清单为空（0 个）**。

## 校验文件说明

`上游原文/SHA256SUMS.txt` 共 **90** 行、**9,386** 字节，自身 SHA-256 为 `b18a5b7fceb981f664b3193934274f987513e6a84dcdebea1500de4fd61ee3c2`。每行格式为 `<64 位小写 sha256>  harfbuzz-15.2.0/<path>`（两个空格），按路径码点升序排列，UTF-8 无 BOM、LF 换行、末尾换行；清单不包含 `上游原文/README.md` 与自身。首行为 `19bfe8f5ed100636cd24ab0c90a3f71c21d8b02d9ba00719447a0faab364d49f  harfbuzz-15.2.0/AUTHORS`；末行为 `ce9da919780e80c77bceba1db61e907af2067c84f68640275245a7979feecba3  harfbuzz-15.2.0/util/hb-subset.cc`。

生成清单后，对 90 个归档文件逐项重新计算 SHA-256 并比对，90 项全部一致；逐项读取归档文件也核对为：无 CR 字节、非空、小于 5 MB、合法 UTF-8、均以 LF 结尾。

## 标记词与禁用语汇说明

归档文件中有 **24 个文件、共 59 处** 含上游自带的标记或注释词，属于本专题自写文档（含本说明）的禁用语汇；按“文件：行号”逐行登记如下（不写出原词，归档原文亦保持原样）：

- `docs/usermanual-integration.xml`：第 432 行
- `src/OT/Color/COLR/COLR.hh`：第 2246 行
- `src/hb-aat-layout-morx-table.hh`：第 539、847、876、1216 行
- `src/hb-blob.cc`：第 219、237、257 行
- `src/hb-buffer-serialize.cc`：第 313、446、464、559、579 行
- `src/hb-buffer.cc`：第 756 行
- `src/hb-font.cc`：第 3166 行
- `src/hb-ft.cc`：第 71 行
- `src/hb-graphite2.cc`：第 256 行
- `src/hb-open-type.hh`：第 142、495、617、793、960 行
- `src/hb-ot-cmap-table.hh`：第 660 行
- `src/hb-ot-hmtx-table.hh`：第 217、423 行
- `src/hb-ot-layout-common.hh`：第 48、1704、1705、2618、3766、3780 行
- `src/hb-ot-layout-gpos-table.hh`：第 38 行
- `src/hb-ot-layout-gsub-table.hh`：第 38 行
- `src/hb-ot-layout-gsubgpos.hh`：第 2936、4373、5925 行
- `src/hb-ot-layout.cc`：第 1176、2461、2598、2601 行
- `src/hb-ot-shape.cc`：第 634、1270 行
- `src/hb-ot-var-common.hh`：第 1559、1832 行
- `src/hb-repacker.hh`：第 79、116、117、119、151、327、330、345、421 行
- `src/hb-shape.cc`：第 268 行
- `src/hb-subset-plan.cc`：第 225 行
- `test/fuzzing/hb-repacker-fuzzer.cc`：第 29、90 行
- `util/hb-subset.cc`：第 396 行

合计 24 个文件 59 处；五篇拆解注释的节选区间均已避开上述行，11 篇自写 Markdown 也未写出这些原词。若后续手工继续摘录这些文件，需要继续避开对应行；归档原文中的字符未做任何改动。

## 完整文件清单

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

## 复验方法与静态声明

1. 在 `上游原文/` 目录下，用 `sha256sum -c SHA256SUMS.txt` 或等价的只读哈希工具校验 90 个路径，应全部通过；单独计算 `SHA256SUMS.txt` 自身应得到 `b18a5b7fceb981f664b3193934274f987513e6a84dcdebea1500de4fd61ee3c2`，大小应为 9,386 字节、90 行。
2. 逐文件核对字节特征：90 个文件无 CR、非空、小于 5 MB、合法 UTF-8、均以 LF 结尾；若有编辑器自动改写换行或编码，应以 `git -C sub_harfbuzz cat-file blob HEAD:<路径>` 重新读取原始字节并覆盖，而不是修改清单。
3. 核对行号与节选：本说明中的行号均为 1-based，相对 `上游原文/harfbuzz-15.2.0/` 的固定提交文件；五篇注释的每一处节选可回到归档原文按闭区间逐行比较，所有节选均避开上节登记的标记词行。
4. 本说明为静态阅读与本地文本/哈希校验结果，未安装 HarfBuzz 或其依赖，未执行构建、配置、整形、子集化、测试、模糊测试或网络探测，全部行为结论未执行、未实测。

相关文档：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md)、[来源说明](../../../../参考资料/来源说明/红队与对抗/HarfBuzz字体整形与表解析边界.md)。

<!-- kb-navigation:start -->

- [harfbuzz-15.2.0/](harfbuzz-15.2.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
