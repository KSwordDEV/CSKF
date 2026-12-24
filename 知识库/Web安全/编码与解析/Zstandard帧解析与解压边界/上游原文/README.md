# 上游原文说明：Zstandard 1.6.0

本目录保存从 `facebook/zstd` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 Zstandard、zstd、CMake、Make、教学解码器、测试或任何依赖，未运行任何压缩、解压、字典训练、CLI 调用、构建或测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/facebook/zstd>
- 标签：`v1.6.0`（annotated tag，`git cat-file -t refs/tags/v1.6.0` 返回 `tag`）
- 标签对象：`f51e6be603b4a801bff221f18929e93bd8d0eff5`
- 标签者：`Nick Terrell <terrelln@fb.com>`
- 标签时间：时间戳 `1795474141 -0800`（`2026-11-23T22:49:01+00:00`）
- 标签消息：`Zstandard v1.6.0`（附 PGP 签名）
- 解引用提交：`916e8e70b33317d469a41ee837e47317807815c8`
- 提交树：`c2b3c570a97cad3f9214594a3036897bd1294d0e`；父提交：`fd0cf25ae24422373db3fd5f4c51d1ebd841a2f7`
- 提交作者与作者时间：`Yann Collet <cyan@meta.com>`，`1795473266 -0800`（`2026-11-23T22:34:26+00:00`）
- 提交者与提交时间：`Nick Terrell <nickrterrell@gmail.com>`，`1795473652 -0500`（`2026-11-23T22:40:52+00:00`）
- 提交主题：`updated changelog for v1.6.0`
- 取得与归档日期：2026-12-23
- 版本声明：`lib/zstd.h` L111-148 定义 `ZSTD_VERSION_MAJOR 1`、`ZSTD_VERSION_MINOR 6`、`ZSTD_VERSION_RELEASE 0`；`doc/zstd_compression_format.md` L17-19 标注格式规范版本 `0.4.5 (2026-05-14)`；`CHANGELOG` 首段标题为 `v1.6.0 (Nov 2026)`；`README.md` L42-53 的基准表仍标注 `zstd 1.5.7`，属于上游文档未随版本同步的痕迹
- 许可：`README.md` L8 声明本仓库为 `BSD` 或 `GPLv2` 双许可的 C 库与命令行工具；`LICENSE`（30 行、1,549 字节）为 BSD 三条款文本，版权行为 `Copyright (c) Meta Platforms, Inc. and affiliates. All rights reserved.`；`COPYING`（339 行、18,091 字节、无末尾换行）为 GNU GPL 第 2 版文本

固定提交下仓库对象树共 696 个树条目，全部为 blob 文件、0 个 gitlink。696 个文件中 14 个含 CR、11 个空文件、0 个不小于 5 MB、27 个不是合法 UTF-8、57 个原始字节没有末尾换行，按“无 CR、非空、小于 5 MB”筛选后的合规候选为 671 个。本目录归档其中 90 个文件，共 3,121,900 字节、73,692 行；其余 606 个路径仅登记未复制，范围见下一节。单文件最大为 `lib/compress/zstd_compress.c`（370,532 字节、8,404 行）。

## 选取与排除

选取原则是保留“格式规范与教学材料 → 公共头与核心共享代码 → 解压器 → 压缩器 → 字典构建器 → CLI 与文件 IO → 许可与构建元数据”链条上可直接引用的文件。`doc/` 归档 11 个：格式规范 `zstd_compression_format.md`、两篇解压器行为记录 `decompressor_errata.md` 与 `decompressor_permissive.md`、文档目录说明 `doc/README.md`、手册 `zstd_manual.html`，以及整个 `doc/educational_decoder/` 目录 6 个文件（C99 教学解码器、头文件、测试壳、单元测试、Makefile 与 README）。`lib/` 归档 56 个：根目录 6 个（`README.md`、`Makefile`、`libzstd.mk`、三个公共头 `zstd.h`/`zdict.h`/`zstd_errors.h`）；`lib/common/` 21 个（位流、FSE/Huffman 公共接口、内存与错误封装、线程池、xxhash、内部头等）；`lib/compress/` 17 个（主压缩器、参数与帧写入、熵表压缩、匹配搜索 fast/double-fast/lazy/opt、长距离匹配、预切分、多线程入口与默认级别表）；`lib/decompress/` 7 个（解压器主文件、块解码、Huffman 解码与 amd64 汇编、DDict 与内部头）；`lib/dictBuilder/` 5 个（COVER、fastCover、zdict、divsufsort 与头文件）。`programs/` 归档 8 个 CLI 与脚本文件，`examples/` 归档 5 个示例，根目录归档 10 个许可、说明、变更日志、贡献/安全/测试指南与构建元数据。

未归档的 606 个路径按目录分布为：`tests/` 264 个（`cli-tests/` 144 个、`fuzz/` 37 个、根目录 32 个、`gzip/` 23 个、`regression/` 14 个、`golden-*` 目录共 12 个、`dict-files/` 与 `golden-dictionaries/` 各 1 个）；`contrib/` 121 个（各语言绑定、外部构建与包装工具）；`build/` 81 个（CMake 与其它构建系统的策略、生成脚本与配置）；`lib/` 48 个（`legacy/` 15 个、`deprecated/` 4 个、`dll/` 5 个、`compress/` 12 个、`common/` 5 个、`dictBuilder/` 1 个、`lib/` 根 5 个、`decompress/` 1 个）；`programs/` 32 个（其它 CLI、平台工程文件与脚本）；`zlibWrapper/` 19 个；`.github/` 16 个（工作流、模板与代码所有者）；`doc/` 10 个（`images/` 9 个与 `educational_decoder/` 1 个未选文件）；`examples/` 9 个；根目录 6 个（`.buckconfig`、`.buckversion`、`.cirrus.yml`、`.gitattributes`、`.gitignore` 与 `CODE_OF_CONDUCT.md`）。未归档内容不影响本专题对帧格式、解压器、压缩器、字典与 CLI 主链路的文本核对；但 `tests/` 的测试驱动与语料、`build/` 的完整构建脚本、`lib/legacy/` 的旧版解码器、`lib/deprecated/` 的弃用接口、`contrib/` 的全部外部绑定与 `doc/images/` 的图示未复制，无法逐项核对旧格式兼容、构建开关组合、历史 API 与文档配图。

本目录 90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件，并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核。90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部为合法 UTF-8；仅 `COPYING` 没有末尾换行（339 行、18,091 字节），归档保留其原始字节，未补换行、未转码、未改任何字符。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与构建元数据 | 10 | 143222 | 2631 |
| 官方文档与教学解码器 | 11 | 342227 | 7280 |
| lib 根：公共头与构建元数据 | 6 | 253810 | 4776 |
| lib/common：公共基础与熵编码公共代码 | 21 | 451309 | 12263 |
| lib/compress：压缩器 | 17 | 1017814 | 23441 |
| lib/decompress：解压器 | 7 | 338947 | 8172 |
| lib/dictBuilder：字典构建器 | 5 | 180450 | 5321 |
| programs：CLI、文件 IO 与工具脚本 | 8 | 378374 | 9392 |
| examples：示例程序 | 5 | 15747 | 416 |
| 合计 | 90 | 3121900 | 73692 |

九个分组合计 90 个文件、3,121,900 字节、73,692 行；单文件最大 `lib/compress/zstd_compress.c`（370,532 字节、8,404 行）。按五类归并：根目录、许可与构建元数据 10 个 / 143,222 字节 / 2,631 行；官方文档与教学解码器 11 个 / 342,227 字节 / 7,280 行；`lib/` 库源码与头文件 56 个 / 2,242,330 字节 / 53,973 行（即 libroot 6 / 253,810 / 4,776，common 21 / 451,309 / 12,263，compress 17 / 1,017,814 / 23,441，decompress 7 / 338,947 / 8,172，dictBuilder 5 / 180,450 / 5,321）；`programs/` CLI 与工具 8 个 / 378,374 字节 / 9,392 行；`examples/` 示例 5 个 / 15,747 字节 / 416 行。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。

归档的 90 个文件均为合法 UTF-8，五篇注释从中节选了 30 个文件；其余 60 个归档文件只在主文、检测映射或本说明中按路径、行号引用，未被节选。`doc/zstd_manual.html` 是单文件 HTML，体量较大但按文本保存；`lib/decompress/huf_decompress_amd64.S` 为汇编源码文本；`programs/zstdgrep` 为 POSIX shell 脚本文本，二者均为纯文本归档，未执行。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,199 字节，自身 SHA-256 为 `3c80b36379b6a7bfc567af52d2a00f57016583d9f67373e99aeec7a1abf216e6`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `zstd-v1.6.0/CHANGELOG`；首行为 `32e93bb94ea91d8835a45e2474eaff790481f9748fed56d0147e20f6d1d45049  zstd-v1.6.0/CHANGELOG`，末行为 `023a93f27cc222f3bcb6875de5482d9a1a91cb48ab6e73d2019fa5aa6c71a2cb  zstd-v1.6.0/programs/zstdgrep`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 标记词与禁用语汇说明

归档文件中有 8 个文件、共 19 行含上游自带的标记词或注释起始符，属于本专题自写文档的禁用语汇；这些位置分别是：`Makefile` 第 351 行；`SECURITY.md` 第 15 行；`lib/common/xxhash.h` 第 779、3899、4673 行；`lib/compress/huf_compress.c` 第 478 行；`lib/compress/zstd_compress.c` 第 2273、2308、3239、4592、6811、7041 行；`lib/compress/zstd_lazy.c` 第 1331、1386、1392、1393、1395 行；`lib/compress/zstd_ldm.c` 第 571 行；`lib/dictBuilder/cover.c` 第 375 行。五篇注释的节选区间均已避开这些行，自写文档中也未引用原词；归档原文本身保持原样，未改动任何字符。若后续手工继续摘录这些文件，需要继续避开相应行。其中 `SECURITY.md` 的禁用行位于文件最末的第 15 行，注释 05 只节选其 L1-14；`lib/compress/zstd_compress.c` 的节选围绕 `ZSTD_compress_frameChunk()` 等区间，已刻意在 L4592 前后断开，分别节选 L4562-4590 与 L4598-4663。

## 取得方式与静态边界

取得方式为对 `https://github.com/facebook/zstd` 做浅克隆并检出标签 `v1.6.0` 对应的提交，再用只读 Git 对象命令列出对象树、读取标签与提交元数据，并把选定路径的 blob 原始字节写入本目录。除浅克隆、只读 Git 对象访问、Python 文本统计与 SHA-256 计算外，本专题没有安装任何依赖、没有调用 CMake、Make 或编译器、没有运行 `zstd`、`zstdgrep`、`harness`、`decodecorpus` 或任何测试程序、没有执行任何压缩、解压、字典训练或模糊测试，也没有访问 GitHub 页面、RFC8878 正文、Meta Bug Bounty 或任何外部链接。所有结论来自固定提交的静态文本与逐文件哈希，未执行、未实测，也未与更早或更晚的标签做 diff。

## 完整文件清单

下面按九个分组列出全部 90 个归档文件的相对路径（相对 `zstd-v1.6.0/`）、字节数与行数；行数按 `splitlines()` 口径统计。除 `COPYING` 外全部文件以 LF 结尾；`COPYING` 无末尾换行，保留原始字节，清单中的哈希也按其无末尾换行的原始字节计算。

### 根目录、许可与构建元数据（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `CHANGELOG` | 57795 | 925 |
| `CMakeLists.txt` | 386 | 11 |
| `CONTRIBUTING.md` | 32967 | 515 |
| `COPYING` | 18091 | 339 |
| `LICENSE` | 1549 | 30 |
| `Makefile` | 16558 | 473 |
| `Package.swift` | 1264 | 36 |
| `README.md` | 11836 | 244 |
| `SECURITY.md` | 952 | 15 |
| `TESTING.md` | 1824 | 43 |

### 官方文档与教学解码器（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `doc/README.md` | 1476 | 26 |
| `doc/decompressor_errata.md` | 6183 | 148 |
| `doc/decompressor_permissive.md` | 4830 | 115 |
| `doc/educational_decoder/Makefile` | 3001 | 83 |
| `doc/educational_decoder/README.md` | 2033 | 41 |
| `doc/educational_decoder/harness.c` | 3515 | 119 |
| `doc/educational_decoder/unit_tests.c` | 8953 | 244 |
| `doc/educational_decoder/zstd_decompress.c` | 90870 | 2324 |
| `doc/educational_decoder/zstd_decompress.h` | 2580 | 61 |
| `doc/zstd_compression_format.md` | 77713 | 1777 |
| `doc/zstd_manual.html` | 141073 | 2342 |

### lib 根：公共头与构建元数据（6 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/Makefile` | 12014 | 389 |
| `lib/README.md` | 13880 | 268 |
| `lib/libzstd.mk` | 8910 | 236 |
| `lib/zdict.h` | 26516 | 481 |
| `lib/zstd.h` | 188212 | 3295 |
| `lib/zstd_errors.h` | 4278 | 107 |

### lib/common：公共基础与熵编码公共代码（21 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/common/allocations.h` | 1623 | 59 |
| `lib/common/bits.h` | 5953 | 205 |
| `lib/common/bitstream.h` | 18759 | 454 |
| `lib/common/compiler.h` | 17829 | 490 |
| `lib/common/cpu.h` | 5438 | 249 |
| `lib/common/entropy_common.c` | 13440 | 341 |
| `lib/common/error_private.c` | 3905 | 64 |
| `lib/common/error_private.h` | 6438 | 158 |
| `lib/common/fse.h` | 30033 | 625 |
| `lib/common/fse_decompress.c` | 12564 | 316 |
| `lib/common/huf.h` | 14119 | 277 |
| `lib/common/mem.h` | 12939 | 422 |
| `lib/common/pool.c` | 11611 | 368 |
| `lib/common/pool.h` | 2569 | 81 |
| `lib/common/portability_macros.h` | 6016 | 202 |
| `lib/common/threading.c` | 5158 | 196 |
| `lib/common/xxhash.h` | 262488 | 7094 |
| `lib/common/zstd_common.c` | 1797 | 57 |
| `lib/common/zstd_deps.h` | 3010 | 123 |
| `lib/common/zstd_internal.h` | 11058 | 326 |
| `lib/common/zstd_trace.h` | 4562 | 156 |

### lib/compress：压缩器（17 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/compress/clevels.h` | 6860 | 134 |
| `lib/compress/fse_compress.c` | 24103 | 625 |
| `lib/compress/hist.c` | 21534 | 488 |
| `lib/compress/huf_compress.c` | 58669 | 1467 |
| `lib/compress/zstd_compress.c` | 370532 | 8404 |
| `lib/compress/zstd_compress_internal.h` | 69815 | 1665 |
| `lib/compress/zstd_compress_literals.c` | 9155 | 235 |
| `lib/compress/zstd_compress_sequences.c` | 20168 | 446 |
| `lib/compress/zstd_compress_superblock.c` | 34550 | 697 |
| `lib/compress/zstd_cwksp.h` | 28892 | 765 |
| `lib/compress/zstd_double_fast.c` | 35355 | 778 |
| `lib/compress/zstd_fast.c` | 38156 | 985 |
| `lib/compress/zstd_lazy.c` | 104438 | 2243 |
| `lib/compress/zstd_ldm.c` | 29359 | 745 |
| `lib/compress/zstd_opt.c` | 71827 | 1578 |
| `lib/compress/zstd_preSplit.c` | 8744 | 238 |
| `lib/compress/zstdmt_compress.c` | 85657 | 1948 |

### lib/decompress：解压器（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/decompress/huf_decompress.c` | 77831 | 1958 |
| `lib/decompress/huf_decompress_amd64.S` | 19676 | 766 |
| `lib/decompress/zstd_ddict.c` | 10740 | 276 |
| `lib/decompress/zstd_ddict.h` | 1997 | 55 |
| `lib/decompress/zstd_decompress.c` | 108862 | 2511 |
| `lib/decompress/zstd_decompress_block.c` | 109172 | 2349 |
| `lib/decompress/zstd_decompress_internal.h` | 10669 | 257 |

### lib/dictBuilder：字典构建器（5 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/dictBuilder/cover.c` | 46435 | 1347 |
| `lib/dictBuilder/cover.h` | 4828 | 152 |
| `lib/dictBuilder/divsufsort.c` | 55876 | 1913 |
| `lib/dictBuilder/fastcover.c` | 28726 | 772 |
| `lib/dictBuilder/zdict.c` | 44585 | 1137 |

### programs：CLI、文件 IO 与工具脚本（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `programs/README.md` | 21159 | 353 |
| `programs/fileio.c` | 155023 | 3942 |
| `programs/fileio.h` | 7357 | 173 |
| `programs/util.c` | 59907 | 1977 |
| `programs/util.h` | 14625 | 388 |
| `programs/zstd.1.md` | 34533 | 712 |
| `programs/zstdcli.c` | 81665 | 1706 |
| `programs/zstdgrep` | 4105 | 141 |

### examples：示例程序（5 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `examples/README.md` | 1891 | 46 |
| `examples/simple_compression.c` | 2058 | 68 |
| `examples/simple_decompression.c` | 2311 | 65 |
| `examples/streaming_decompression.c` | 3650 | 100 |
| `examples/streaming_memory_usage.c` | 5837 | 137 |

<!-- kb-navigation:start -->

- [zstd-v1.6.0/](zstd-v1.6.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
