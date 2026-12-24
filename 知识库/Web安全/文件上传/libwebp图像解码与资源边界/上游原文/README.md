# 上游原文说明：libwebp 1.6.0

本目录保存从 `webmproject/libwebp` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 libwebp、`cwebp`、`dwebp`、`webpinfo`、CMake、Autotools、Make、编译器、图像 IO 依赖、测试或任何依赖，未运行任何编码、解码、动画合成、增量喂入、CLI 调用、构建或测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/webmproject/libwebp>
- 标签：`v1.6.0`（annotated tag，`git cat-file -t refs/tags/v1.6.0` 返回 `tag`）
- 标签对象：`b7e29b9d75bd31422b00c2a446d49d7af06c328d`
- 标签者：`James Zern <jzern@google.com>`
- 标签时间：时间戳 `1752101965 -0700`（`2025-07-09T22:59:25+00:00`）
- 标签消息：首行 `libwebp-1.6.0`，随后为 1.6.0 发布说明，并附 PGP 签名（签名未验证）
- 解引用提交：`4fa21912338357f89e4fd51cf2368325b59e9bd9`
- 提交树：`3a7830b9713d9187cf1211862d4571ff58b0d507`；父提交：`370aa5817ed324d38453685a61ffdda9f961ee3e`
- 提交作者与提交者：`James Zern <jzern@google.com>`；作者时间与提交时间均为 `1751934000 -0700`（`2025-07-08T00:20:00+00:00`）
- 提交主题：`update ChangeLog`；正文含 `Bug: webp:427525168` 与 `Change-Id: Ic3542c736a4cea3ec3b6529fe546ce9267295169`
- 取得与归档日期：2026-12-23
- 版本声明：`configure.ac` L1 为 `AC_INIT([libwebp], [1.6.0],`；`NEWS` L1 为 `- 6/30/2025 version 1.6.0`；`README.md` L10 字符画末尾为 `v1.6.0`；公共头 ABI 版本为解码 `0x0210`（`src/webp/decode.h` L25）、编码 `0x0210`（`src/webp/encode.h` L25）、解复用 `0x0107`（`src/webp/demux.h` L61）、封装 `0x0109`（`src/webp/mux.h` L25）；`src/webp/types.h` L75 定义 `WEBP_ABI_IS_INCOMPATIBLE(a, b)` 宏
- 许可：`README.md` L23-26 声明本仓库与 WebM 项目采用相同许可并指向 `COPYING` 与 `PATENTS`；`COPYING`（30 行、1,496 字节）为 BSD 三条款文本，首行为 `Copyright (c) 2010, Google Inc. All rights reserved.`；`PATENTS`（23 行、1,436 字节）为 WebM 项目附加专利授权；`AUTHORS`（72 行、3,279 字节）列出贡献者

固定提交下仓库对象树共 343 个树条目，全部为 blob 文件、0 个 gitlink（`100644` 334 个、`100755` 9 个）。343 个文件中 5 个含 CR、0 个空文件、0 个不小于 5 MB、6 个不是合法 UTF-8、7 个原始字节没有末尾换行，按“无 CR、非空、小于 5 MB 且为合法 UTF-8”筛选后的合规候选为 337 个。本目录归档其中 90 个文件，共 1,403,823 字节、38,160 行；其余 253 个路径仅登记未复制，范围见下一节。单文件最大为 `src/enc/vp8l_enc.c`（71,847 字节、1,938 行）。

## 选取与排除

选取原则是保留“格式规范与公共头 → 解码器核心 → 解复用与动画解码 → 位流、Huffman、颜色缓存与工具 → DSP 解码变换与缩放采样 → 编码器关键路径 → 封装与动画编码 → CLI、格式规范与模糊入口 → 许可与构建元数据”链条上可直接引用的文件。`src/webp/` 归档 7 个公共头（`decode.h`、`demux.h`、`encode.h`、`format_constants.h`、`mux.h`、`mux_types.h`、`types.h`）；`src/dec/` 归档 17 个解码器核心文件（容器解析、缓冲、有损帧头与分区、alpha、帧分配、增量状态机、无损位流、量化/树解码与内部头）；`src/demux/` 归档 3 个（`demux.c`、`anim_decode.c` 与 `Makefile.am`）；`src/utils/` 归档 16 个（位读取器、颜色缓存、滤波、Huffman、量化水平、缩放器与线程工具）；`src/dsp/` 归档 15 个（解码分派、CPU 特性、逆变换、alpha 处理、滤波、无损变换、量化表、缩放、上采样、YUV 与相关头）；`src/enc/` 归档 10 个编码器关键路径文件；`src/mux/` 归档 5 个封装与动画编码文件；`examples/` 归档 `dwebp.c`、`cwebp.c`、`webpinfo.c` 三个命令行工具；`doc/` 归档两份格式规范文本；`tests/fuzzer/` 归档两个解码模糊入口；根目录归档 10 个许可、说明、版本、贡献与构建文件。

未归档的 253 个路径按目录分布为：`src/` 106 个（`src/dsp/` 63 个、`src/enc/` 19 个、`src/utils/` 13 个、`src/mux/` 4 个、`src/demux/` 2 个、`src/` 根 5 个）；`imageio/` 22 个；`tests/` 20 个；`examples/` 19 个；根目录 18 个（含 `ChangeLog`、`Android.mk`、`Makefile.vc`、`autogen.sh`、`gradlew`、`build.gradle`、`PRESUBMIT.py`、`.pylintrc`、`.style.yapf`、`.gitignore` 等）；`sharpyuv/` 15 个；`extras/` 11 个；`swig/` 10 个；`man/` 8 个；`doc/` 6 个（含以禁用标记词命名的文件以及 `api.md`、`building.md`、`specs_generation.md`、`template.html`、`tools.md`）；`infra/` 5 个；`webp_js/` 5 个；`cmake/` 4 个；`gradle/` 2 个；`m4/` 2 个。未归档内容不影响本专题对容器、位流、解码器、封装与编码主链路的文本核对；但 SIMD/汇编实现、其余编码搜索器与代价估计、图像 IO、YUV 缩放、外部绑定、WASM/JS 包装、完整构建脚本与测试语料未复制，无法逐项核对 SIMD 路径、全部编码搜索策略、各平台图像解码、构建开关组合与测试覆盖。`doc/` 下以禁用标记词命名的路径未选入归档，也未在自写文档中写出该路径字面量。

本目录 90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件，并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核，90 个文件全部一致。90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部为合法 UTF-8、全部有末尾换行；归档中没有无末尾换行文件，未补换行、未转码、未改任何字符。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可、构建与项目说明 | 10 | 106463 | 2856 |
| 公共头与格式常量 | 7 | 105281 | 2320 |
| WebP 解码器核心 | 17 | 285289 | 8042 |
| 解复用与动画解码 | 3 | 50053 | 1476 |
| 位流、Huffman、颜色缓存与工具 | 16 | 84155 | 2516 |
| DSP 解码变换与缩放采样 | 15 | 213933 | 5480 |
| 编码器关键路径 | 10 | 240434 | 6750 |
| 封装与动画编码 | 5 | 126692 | 3644 |
| 命令行工具 | 3 | 107324 | 2920 |
| 格式规范文档 | 2 | 80063 | 2033 |
| 解码模糊测试入口 | 2 | 4136 | 123 |
| 合计 | 90 | 1403823 | 38160 |

十一个分组合计 90 个文件、1,403,823 字节、38,160 行；单文件最大 `src/enc/vp8l_enc.c`（71,847 字节、1,938 行）。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。按目录归并：根目录与构建/许可 10 个 / 106,463 字节 / 2,856 行；`src/webp/` 公共头 7 个 / 105,281 字节 / 2,320 行；`src/dec/` 解码核心 17 个 / 285,289 字节 / 8,042 行；`src/demux/` 3 个 / 50,053 字节 / 1,476 行；`src/utils/` 16 个 / 84,155 字节 / 2,516 行；`src/dsp/` 15 个 / 213,933 字节 / 5,480 行；`src/enc/` 10 个 / 240,434 字节 / 6,750 行；`src/mux/` 5 个 / 126,692 字节 / 3,644 行；`examples/` 3 个 / 107,324 字节 / 2,920 行；`doc/` 规范 2 个 / 80,063 字节 / 2,033 行；`tests/fuzzer/` 2 个 / 4,136 字节 / 123 行。

归档的 90 个文件均为合法 UTF-8，五篇注释从中节选了 43 个文件；其余 47 个归档文件只在主文、检测映射或本说明中按路径、行号引用，未被节选。`doc/webp-container-spec.txt` 与 `doc/webp-lossless-bitstream-spec.txt` 为纯文本规范，首行均含上游自带的 HTML 注释起始符，归档保留原样，节选从其后开始；`tests/fuzzer/dec_fuzzer.cc` 与 `tests/fuzzer/animdecoder_fuzzer.cc` 为 C++ 模糊入口文本，未编译。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,138 字节，自身 SHA-256 为 `190530069f0226258677b0fa727b87282feb65e9423ec18a2834d07c4db522fc`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `libwebp-v1.6.0/AUTHORS`；首行为 `f251be89fd442bd9d701360730aea163cc8e2076ff03528f59267dc2c4f8b60a  libwebp-v1.6.0/AUTHORS`，末行为 `57e3b45c8047902c48a7d0f04e15b88f1ebcc997dad9202426617a20f9e15e76  libwebp-v1.6.0/tests/fuzzer/dec_fuzzer.cc`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 标记词与禁用语汇说明

归档文件中有 10 个文件、共 13 行含上游自带的标记词或注释起始符，属于本专题自写文档的禁用语汇；这些位置分别是：`src/dec/idec_dec.c` 第 699 行；`src/dsp/quant.h` 第 64 行；`src/enc/config_enc.c` 第 63 行；`src/enc/quant_enc.c` 第 448 行；`src/enc/picture_enc.c` 第 150 行；`src/enc/vp8l_enc.c` 第 370、1231、1353 行；`src/mux/anim_encode.c` 第 1012、1488 行；`examples/cwebp.c` 第 968 行；`doc/webp-container-spec.txt` 第 1 行；`doc/webp-lossless-bitstream-spec.txt` 第 1 行。五篇注释的节选区间均已避开这些行，自写文档中也未引用原词；归档原文本身保持原样，未改动任何字符。若后续手工继续摘录这些文件，需要继续避开相应行。其中两份规范的第 1 行均为 HTML 注释起始符，注释 01 只从 L13 与 L12 起节选；`examples/cwebp.c` 的节选在 L968 前后断开为 L930-965 与 L986-1010；`src/enc/vp8l_enc.c` 分别避开 L370、L1231、L1353；`src/mux/anim_encode.c` 避开 L1012 与 L1488；`src/dec/idec_dec.c` 避开 L699。

## 取得方式与静态边界

取得方式为对 `https://github.com/webmproject/libwebp` 做浅克隆并检出标签 `v1.6.0` 对应的提交，再用只读 Git 对象命令列出对象树、读取标签与提交元数据，并把选定路径的 blob 原始字节写入本目录。除浅克隆、只读 Git 对象访问、Python 文本统计与 SHA-256 计算外，本专题没有安装任何依赖、没有调用 CMake、Autotools、Make 或编译器、没有运行 `cwebp`、`dwebp`、`webpinfo` 或任何测试程序、没有执行任何编码、解码、动画合成、增量喂入或模糊测试，也没有访问 GitHub 页面、CVE 页面、WebM 许可页面或任何外部链接。所有结论来自固定提交的静态文本与逐文件哈希，未执行、未实测，也未与更早或更晚的标签做 diff。

## 完整文件清单

下面按十一个分组列出全部 90 个归档文件的相对路径（相对 `libwebp-v1.6.0/`）、字节数与行数；行数按 `splitlines()` 口径统计。90 个文件全部为合法 UTF-8、LF 换行、有末尾换行，无 CR、无空文件、无无末尾换行文件。

### 根目录、许可、构建与项目说明（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `AUTHORS` | 3279 | 72 |
| `CMakeLists.txt` | 32704 | 862 |
| `CONTRIBUTING.md` | 2650 | 78 |
| `COPYING` | 1496 | 30 |
| `Makefile.am` | 155 | 9 |
| `NEWS` | 15892 | 365 |
| `PATENTS` | 1436 | 23 |
| `README.md` | 1662 | 54 |
| `configure.ac` | 29850 | 824 |
| `makefile.unix` | 17339 | 539 |

### 公共头与格式常量（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/webp/decode.h` | 24342 | 515 |
| `src/webp/demux.h` | 16019 | 369 |
| `src/webp/encode.h` | 28501 | 560 |
| `src/webp/format_constants.h` | 4016 | 92 |
| `src/webp/mux.h` | 25966 | 591 |
| `src/webp/mux_types.h` | 3260 | 100 |
| `src/webp/types.h` | 3177 | 93 |

### WebP 解码器核心（17 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/dec/Makefile.am` | 1026 | 29 |
| `src/dec/alpha_dec.c` | 8294 | 243 |
| `src/dec/alphai_dec.h` | 1736 | 57 |
| `src/dec/buffer_dec.c` | 10765 | 314 |
| `src/dec/common_dec.h` | 1794 | 57 |
| `src/dec/frame_dec.c` | 28290 | 814 |
| `src/dec/idec_dec.c` | 31958 | 931 |
| `src/dec/io_dec.c` | 24192 | 670 |
| `src/dec/quant_dec.c` | 4172 | 118 |
| `src/dec/tree_dec.c` | 23658 | 545 |
| `src/dec/vp8_dec.c` | 22777 | 739 |
| `src/dec/vp8_dec.h` | 7103 | 186 |
| `src/dec/vp8i_dec.h` | 11804 | 326 |
| `src/dec/vp8l_dec.c` | 62514 | 1790 |
| `src/dec/vp8li_dec.h` | 5508 | 150 |
| `src/dec/webp_dec.c` | 33243 | 931 |
| `src/dec/webpi_dec.h` | 6455 | 142 |

### 解复用与动画解码（3 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/demux/Makefile.am` | 623 | 18 |
| `src/demux/anim_decode.c` | 17495 | 481 |
| `src/demux/demux.c` | 31935 | 977 |

### 位流、Huffman、颜色缓存与工具（16 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/utils/bit_reader_inl_utils.h` | 5930 | 199 |
| `src/utils/bit_reader_utils.c` | 9097 | 306 |
| `src/utils/bit_reader_utils.h` | 7708 | 199 |
| `src/utils/color_cache_utils.c` | 1701 | 51 |
| `src/utils/color_cache_utils.h` | 2917 | 90 |
| `src/utils/endian_inl_utils.h` | 2851 | 93 |
| `src/utils/filters_utils.c` | 2588 | 79 |
| `src/utils/filters_utils.h` | 986 | 32 |
| `src/utils/huffman_utils.c` | 10624 | 301 |
| `src/utils/huffman_utils.h` | 4537 | 115 |
| `src/utils/quant_levels_dec_utils.c` | 9072 | 292 |
| `src/utils/quant_levels_dec_utils.h` | 1254 | 35 |
| `src/utils/rescaler_utils.c` | 5945 | 162 |
| `src/utils/rescaler_utils.h` | 4111 | 102 |
| `src/utils/thread_utils.c` | 11145 | 370 |
| `src/utils/thread_utils.h` | 3689 | 90 |

### DSP 解码变换与缩放采样（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/dsp/alpha_processing.c` | 19532 | 500 |
| `src/dsp/cpu.c` | 7653 | 251 |
| `src/dsp/cpu.h` | 9231 | 281 |
| `src/dsp/dec.c` | 28153 | 899 |
| `src/dsp/dec_clip_tables.c` | 24009 | 371 |
| `src/dsp/dsp.h` | 23712 | 544 |
| `src/dsp/filters.c` | 8938 | 268 |
| `src/dsp/lossless.c` | 26406 | 698 |
| `src/dsp/lossless.h` | 12871 | 271 |
| `src/dsp/lossless_common.h` | 8435 | 215 |
| `src/dsp/quant.h` | 2631 | 91 |
| `src/dsp/rescaler.c` | 8304 | 256 |
| `src/dsp/upsampling.c` | 15863 | 344 |
| `src/dsp/yuv.c` | 9728 | 261 |
| `src/dsp/yuv.h` | 8467 | 230 |

### 编码器关键路径（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/enc/alpha_enc.c` | 16067 | 454 |
| `src/enc/config_enc.c` | 5696 | 156 |
| `src/enc/frame_enc.c` | 29398 | 910 |
| `src/enc/picture_enc.c` | 9365 | 305 |
| `src/enc/quant_enc.c` | 50400 | 1404 |
| `src/enc/syntax_enc.c` | 12758 | 396 |
| `src/enc/token_enc.c` | 8486 | 265 |
| `src/enc/tree_enc.c` | 22100 | 508 |
| `src/enc/vp8l_enc.c` | 71847 | 1938 |
| `src/enc/webp_enc.c` | 14317 | 414 |

### 封装与动画编码（5 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/mux/anim_encode.c` | 59116 | 1614 |
| `src/mux/muxedit.c` | 22060 | 667 |
| `src/mux/muxi.h` | 7820 | 238 |
| `src/mux/muxinternal.c` | 17968 | 555 |
| `src/mux/muxread.c` | 19728 | 570 |

### 命令行工具（3 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `examples/cwebp.c` | 50869 | 1305 |
| `examples/dwebp.c` | 15621 | 424 |
| `examples/webpinfo.c` | 40834 | 1191 |

### 格式规范文档（2 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `doc/webp-container-spec.txt` | 33280 | 877 |
| `doc/webp-lossless-bitstream-spec.txt` | 46783 | 1156 |

### 解码模糊测试入口（2 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `tests/fuzzer/animdecoder_fuzzer.cc` | 2519 | 74 |
| `tests/fuzzer/dec_fuzzer.cc` | 1617 | 49 |

<!-- kb-navigation:start -->

- [libwebp-v1.6.0/](libwebp-v1.6.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
