# libwebp 图像解码与资源边界

本专题以 libwebp 仓库（标签 `v1.6.0`，annotated tag 对象 `b7e29b9d75bd31422b00c2a446d49d7af06c328d`，解引用提交 `4fa21912338357f89e4fd51cf2368325b59e9bd9`，提交日期 2025-07-08）为样本，拆解“不可信 WebP 文件、RIFF 分块容器、有损或无损位流、透明通道与动画帧进入解码器”这条链路上，容器长度与块边界、`VP8X` 画布尺寸与图像区域声明、VP8 帧头与首分区、VP8L 变换与调色板、前缀码与元前缀组、LZ77 回退与颜色缓存、输出缓冲区计算、增量解码状态机、解复用与动画合成、封装校验、CLI 诊断与模糊入口分别在哪些检查点被约束。重点不在于“怎样调用 `cwebp` 生成图片”，而在于：规范允许哪些编码组合、参考实现必须校验哪些字段、哪些声明值会放大分配与计算、增量入口与一次性入口的边界差异、检测方能在返回值、状态对象、`webpinfo` 文本与进程资源曲线中看到什么，以及哪些结论只是静态推演。

内容全部来自公开仓库固定提交的源码、两份格式规范、构建文本与许可声明的静态阅读和文本分析。没有安装、编译、启动或执行 libwebp、`cwebp`、`dwebp`、`webpinfo`、CMake、Autotools、Make、编译器、测试驱动或任何依赖；没有运行任何编码、解码、动画合成、增量喂入、CLI 调用或模糊测试；没有启动任何服务、脚本、隔离验证环境或网络探测。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、RIFF/VP8X 容器与块边界、VP8 有损帧头/分区/重建/滤波、VP8L 无损位流/变换/Huffman/颜色缓存、位流与工具模块、输出缓冲与增量解码、解复用/动画合成、DSP/alpha/缩放采样、公共头/ABI/配置校验、编码器主路径、封装与动画编码、CLI 与模糊入口、构建/许可/版本变更、检测与攻击面综合、检测衔接/已知缺口/静态边界 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-容器规范与公共接口注释.md](拆解注释/01-容器规范与公共接口注释.md) | `doc/webp-container-spec.txt` 的 RIFF/VP8X/块布局/动画/alpha/画布组装，`doc/webp-lossless-bitstream-spec.txt` 的变换/LZ77/颜色缓存/前缀码，`src/webp/format_constants.h` 的格式常量，`decode.h`/`demux.h`/`encode.h` 的公共接口与 ABI 版本 |
| [拆解注释/02-容器解析有损帧与增量解码注释.md](拆解注释/02-容器解析有损帧与增量解码注释.md) | `src/dec/webp_dec.c` 的 RIFF/VP8X/可选块/主块解析与配置校验，`buffer_dec.c` 的输出缓冲校验与分配，`vp8_dec.c` 的帧头/分区/残差/解码入口，`alpha_dec.c` 的透明通道解析与行解码，`frame_dec.c` 的内存分配与线程缓存，`idec_dec.c` 的增量状态机与输出查询 |
| [拆解注释/03-无损解码熵表位流与DSP注释.md](拆解注释/03-无损解码熵表位流与DSP注释.md) | `src/dec/vp8l_dec.c` 的无损头/变换/调色板/Huffman 表/元前缀组/LZ77 循环/增量检查点，`bit_reader_utils.c` 的两套位读取器，`huffman_utils.c` 的两级表构建，`dsp/lossless.c` 的四种反变换与颜色转换，`dsp/alpha_processing.c`、`io_dec.c` 与 `rescaler_utils.c` 的 alpha 与缩放路径 |
| [拆解注释/04-解复用动画封装与编码器注释.md](拆解注释/04-解复用动画封装与编码器注释.md) | `src/demux/demux.c` 的容器头/扩展块/帧边界校验，`anim_decode.c` 的画布与混合，`src/mux/muxread.c` 与 `muxinternal.c` 的封装解析与校验，`anim_encode.c` 的动画编码选项与帧添加，`src/enc/webp_enc.c`、`config_enc.c`、`vp8l_enc.c`、`picture_enc.c` 的编码配置与主路径 |
| [拆解注释/05-工具模糊入口与构建许可注释.md](拆解注释/05-工具模糊入口与构建许可注释.md) | `examples/dwebp.c`、`cwebp.c`、`webpinfo.c` 的命令行流程与容器校验，`tests/fuzzer/dec_fuzzer.cc` 与 `animdecoder_fuzzer.cc` 的模糊入口约束，`README.md`、`COPYING`、`PATENTS`、`NEWS`、`configure.ac`、`CMakeLists.txt` 的文档、许可与构建声明 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `libwebp-v1.6.0`、标签对象与提交元数据、BSD 三条款许可与专利授权说明、选取与排除范围、11 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制、10 个文件 13 处禁用行登记 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `libwebp-v1.6.0/AUTHORS`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/libwebp图像解码与资源边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为标签 `v1.6.0` 解引用的提交 `4fa21912338357f89e4fd51cf2368325b59e9bd9`（annotated tag 对象 `b7e29b9d75bd31422b00c2a446d49d7af06c328d`，标签者 `James Zern <jzern@google.com>`，标签时间戳 `1752101965 -0700` 即 `2025-07-09T22:59:25+00:00`，标签消息首行 `libwebp-1.6.0` 并附 PGP 签名、签名未验证；提交树 `3a7830b9713d9187cf1211862d4571ff58b0d507`，父提交 `370aa5817ed324d38453685a61ffdda9f961ee3e`；作者与提交者均为 `James Zern <jzern@google.com>`，时间 `1751934000 -0700` 即 `2025-07-08T00:20:00+00:00`，提交主题 `update ChangeLog`；取得与归档日期 2026-12-23）；`configure.ac` L1 为 `AC_INIT([libwebp], [1.6.0],`，`NEWS` L1 为 `- 6/30/2025 version 1.6.0`，`README.md` L10 为 `v1.6.0`；公共头 ABI 版本为解码 `0x0210`、编码 `0x0210`、解复用 `0x0107`、封装 `0x0109`；`README.md` L23-26 声明与 WebM 项目相同许可，`COPYING`（30 行、1,496 字节）为 BSD 三条款文本，`PATENTS`（23 行、1,436 字节）为附加专利授权；整树 343 个树条目全部为 blob、0 个 gitlink，5 个含 CR、0 个空文件、6 个非 UTF-8、7 个无末尾换行、0 个不小于 5 MB，合规候选 337 个，专题归档 90 个、仅登记未复制 247 个；归档 90 个文件共 1,403,823 字节、38,160 行，单文件最大 `src/enc/vp8l_enc.c`（71,847 字节、1,938 行），分为根目录与构建/许可 10 个、公共头 7 个、解码器核心 17 个、解复用与动画解码 3 个、位流/Huffman/工具 16 个、DSP 15 个、编码器 10 个、封装与动画编码 5 个、CLI 3 个、规范 2 个、模糊入口 2 个共十一组；整体链路为容器规范 → 公共 API → 有损/无损解码器 → 解复用与动画合成 → 封装与编码器 → CLI 与模糊入口。
2. 读第 3～5 章，对照 [01 注释](拆解注释/01-容器规范与公共接口注释.md)：`RIFF` 长度与块载荷上限 `MAX_CHUNK_PAYLOAD` 为 4,294,967,286，块头 8 字节、`RIFF` 头 12 字节、`VP8X` 载荷 10 字节、`ANMF` 头 16 字节、`ANIM` 载荷 6 字节；`VP8X` 画布宽高为 24 位值加 1，`MAX_CANVAS_SIZE` 为 `1 << 24`，`MAX_IMAGE_AREA` 为 `1ULL << 32`，`MAX_LOOP_COUNT` 为 `1 << 16`，`MAX_DURATION` 与 `MAX_POSITION_OFFSET` 为 `1 << 24`；VP8 签名 `0x9d012a`、帧头 10 字节、首分区上限 `1 << 19`、token 分区上限 `1 << 24`；VP8L 魔数 `0x2f`、帧头 5 字节、宽高各 14 位加 1、版本 3 位为 0、调色板最大 256 色、颜色缓存 1 至 11 位、Huffman 码长最大 15、变换最多 4 种且每种最多一次；`decode.h`/`demux.h`/`encode.h` 定义 `VP8StatusCode` 八态、`WebPIDecoder`、`WebPDemuxState`、`WebPAnimDecoder` 与 `WebPConfig` 等接口。
3. 读第 6～8 章，对照 [02 注释](拆解注释/02-容器解析有损帧与增量解码注释.md)：`ParseRIFF` 检查 `RIFF`/`WEBP` 与长度范围，`ParseVP8X` 检查块长 10 与 64 位面积上限，`ParseOptionalChunks` 按偶数化长度跳过可选块并在遇到 `VP8 `/`VP8L` 时停止，`ParseHeadersInternal` 校验画布与主图像尺寸一致；`buffer_dec.c` 的 `AllocateBuffer` 拒绝 `width * kModeBpp >= 1ULL << 31` 并用 64 位计算总字节，`CheckDecBuffer` 对 YUV/RGB 分别核对最小尺寸；`vp8_dec.c` 的 `VP8GetHeaders` 校验版本、显示标志、关键帧、首分区长度并只支持关键帧，`ParsePartitions`/`ParseResiduals` 处理分区与系数；`alpha_dec.c` 检查 alpha 头保留位与压缩长度，`frame_dec.c` 的 `AllocateMemory` 用 64 位累加并检查溢出，`idec_dec.c` 的增量状态机在首分区完整后进入宏块循环，失败时保存上下文并返回 `SUSPENDED`。
4. 读第 9 章与第 5 章后半，对照 [03 注释](拆解注释/03-无损解码熵表位流与DSP注释.md)：`ReadTransform` 用 `transforms_seen` 防止重复类型，`ExpandColorMap` 把调色板扩展到打包位数对应容量，`ReadHuffmanCodeLengths` 与 `BuildHuffmanTable` 校验码长上限、层内码字数与前缀完整性，`ReadHuffmanCodes` 在元前缀组超过 1000 或超过像素数时重映射组号，`DecodeImageData` 在 LZ77 回退前检查 `src - data < dist` 与 `src_end - src < length`，每 8 行在增量模式下保存/恢复状态；`bit_reader_utils.c` 的 VP8L 读取器用 64 位窗口与 `eos` 标志，`dsp/lossless.c` 实现预测、交叉颜色、减去绿色与颜色索引四类反变换，`dsp/alpha_processing.c` 与 `io_dec.c` 处理预乘 alpha、缩放与行发射。
5. 读第 10～12 章，对照 [04 注释](拆解注释/04-解复用动画封装与编码器注释.md)：`demux.c` 的 `ReadHeader`/`ParseVP8X`/`ParseVP8XChunks`/`IsValidExtendedFormat` 对容器、动画标志、帧偏移与 alpha 顺序做全量检查；`anim_decode.c` 的 `WebPAnimDecoderGetNext` 按关键帧与上一帧处置方式选择清零或复制画布，并按 `WEBP_MUX_BLEND` 补做混合；`muxread.c` 的 `ChunkVerifyAndAssign`/`MuxImageParse`/`WebPMuxCreateInternal` 与 `muxinternal.c` 的 `MuxValidate` 校验块长度、`ANMF` 子块与标志一致性；`webp_enc.c` 的 `WebPEncode` 依次校验配置与图像、按有损/无损分支与 `WEBP_MAX_DIMENSION` 16383 限制；`config_enc.c` 的 `WebPValidateConfig` 检查参数闭区间，`vp8l_enc.c` 的 `ApplyPalette`/`MapImageFromPalette`/`EncodeImageInternal` 完成调色板与位流写出。
6. 读第 13～14 章，对照 [05 注释](拆解注释/05-工具模糊入口与构建许可注释.md)：`dwebp.c` 校验 `-external_memory` 0 至 2、已知像素格式与输入文件，按 `WebPGetFeatures` 选择颜色空间并调用 `WebPDecode` 或增量入口；`cwebp.c` 检查宽高与选项范围，`-resize_mode` 支持 `down_only`/`up_only`/`always`，失败时读取 `WebPPicture.error_code`；`webpinfo.c` 的 `ParseRIFFHeader`/`ParseChunk`/`ProcessVP8XChunk`/`Validate` 检查 RIFF、块长度、`VP8X` 与标志一致性，但只做头部解析；两个 fuzzer 分别断言完整解码不得返回 `SUSPENDED`/`USER_ABORT`，并在动画解码前把总像素限制在 `2684354560 / 4 / 2` 以内；`README.md`/`COPYING`/`PATENTS`/`NEWS`/`configure.ac`/`CMakeLists.txt` 提供许可、版本历史与构建开关文本。
7. 读 [检测映射.md](检测映射.md)。先看“未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则”的声明，再用 C1～C9 行为链检查观测点覆盖；C1～C9 依次覆盖容器与块边界、`VP8X` 画布与图像区域、有损帧头与分区、无损变换与调色板、Huffman 表与元前缀组、LZ77 回退与增量恢复、输出缓冲与缩放裁剪、增量状态机与动画合成、封装校验与 CLI/模糊入口。第 6 节只是查询与验证方向的文字草稿，第 7 节的隔离验证设计未执行；需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验。
8. 需要了解未归档范围、逐文件禁用行号、归档命令与校验细节时，读 [上游原文/README.md](上游原文/README.md)、[来源说明](../../../参考资料/来源说明/红队与对抗/libwebp图像解码与资源边界.md) 与 [拆解注释/README.md](拆解注释/README.md)；五篇注释共 125 处节选、覆盖 43 个归档文件，索引页给出每篇覆盖区间与复验方法，主文第 16 章汇总已知缺口与静态边界。

## 证据状态

- 静态来源：GitHub 仓库 `webmproject/libwebp` 标签 `v1.6.0`（annotated tag 对象 `b7e29b9d75bd31422b00c2a446d49d7af06c328d`，解引用提交 `4fa21912338357f89e4fd51cf2368325b59e9bd9`，提交日期 2025-07-08）的 90 个选定文件（根目录、许可与构建 10 个；公共头与格式常量 7 个；解码器核心 17 个；解复用与动画解码 3 个；位流/Huffman/工具 16 个；DSP 15 个；编码器 10 个；封装与动画编码 5 个；CLI 3 个；规范 2 个；模糊入口 2 个），共 1,403,823 字节、38,160 行，单文件最大为 `src/enc/vp8l_enc.c`（71,847 字节、1,938 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,138 字节，SHA-256 为 `190530069f0226258677b0fa727b87282feb65e9423ec18a2834d07c4db522fc`）。行号均相对 `上游原文/libwebp-v1.6.0/` 中的固定提交文件；90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部为合法 UTF-8、全部有末尾换行；10 个归档文件 13 行含上游自带的禁用词，均未在节选或自写文档中引用。
- 源码分析：机制主文（16 个二级章节，去代码块汉字数以本地校验为准）、五篇逐段注释（每篇 15～28 处上游原文精确节选，覆盖 43 个归档文件，代码字符未改动）与检测映射中的调用链、常量、默认值、分支与差异均来自上述文件；所有容器解析、位流解码、缓冲区计算、增量状态、动画合成、封装校验与编码流程语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 libwebp 及其依赖（CMake、Autotools、Make、编译器、链接器、测试驱动、fuzzer），未执行任何编码、解码、动画合成、增量喂入、CLI 调用、模糊测试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象；未访问 issue、CVE 或发布页面，未验证 PGP 签名）。
- 已知缺口：未选的 247 个路径（`src/dsp/` 的 SIMD/汇编实现、`src/enc/` 的其余匹配搜索与代价估计、`src/utils/` 的其余工具、`imageio/`、`extras/`、`sharpyuv/`、`tests/` 的非 fuzzer 语料与驱动、`examples/` 的其余工具、`cmake/`、`m4/`、`gradle/`、`swig/`、`webp_js/`、`man/`、`doc/` 的其余文件、`doc/` 下以禁用标记词命名的文件与 `ChangeLog` 等）未归档，因此 SIMD 路径、完整编码搜索策略、图像 IO、外部绑定、完整构建开关组合与测试覆盖不能从归档确认；五篇注释只覆盖部分归档文件；未做历史 diff，`NEWS` 修复编号与 CVE 未访问 issue/CVE 页面核对；未在 x86、ARM、WASM、大小端、`WEBP_REDUCE_SIZE`、`WEBP_USE_THREAD`、禁用 SIMD 或 32 位构建下实测。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/libwebp图像解码与资源边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/webmproject/libwebp>，标签 `v1.6.0`（annotated tag 对象 `b7e29b9d75bd31422b00c2a446d49d7af06c328d`，标签者 `James Zern <jzern@google.com>`，标签时间戳 `1752101965 -0700` 即 `2025-07-09T22:59:25+00:00`，标签消息首行 `libwebp-1.6.0` 并附 PGP 签名、签名未验证；解引用提交 `4fa21912338357f89e4fd51cf2368325b59e9bd9`，提交树 `3a7830b9713d9187cf1211862d4571ff58b0d507`，父提交 `370aa5817ed324d38453685a61ffdda9f961ee3e`，作者与提交者 `James Zern <jzern@google.com>`，时间 `1751934000 -0700` 即 `2025-07-08T00:20:00+00:00`，提交主题 `update ChangeLog`），取得日期 2026-12-23。`README.md` L23-26 声明与 WebM 项目相同许可并指向 `COPYING` 与 `PATENTS`；`COPYING`（30 行、1,496 字节）为 BSD 三条款文本，`PATENTS`（23 行、1,436 字节）为附加专利授权；`NEWS` 首段列出 1.6.0 的 API 变更、优化与修复声明。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/libwebp-v1.6.0/` 共 90 个文件、1,403,823 字节、38,160 行，单文件最大 `src/enc/vp8l_enc.c`（71,847 字节、1,938 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节并逐文件用 `sha1("blob " + 长度 + "\\0" + 原始字节)` 与对象树 blob SHA-1 复核，未复制工作区副本，未检出 Git 历史与其它分支；全部为 LF 换行、无 CR、无空文件、合法 UTF-8、有末尾换行。`COPYING` 与 `PATENTS` 为许可与专利文本，五篇注释按行号节选相关内容。
- 仅登记未复制：247 个未选路径（`src/dsp/` 的 SIMD/汇编实现、`src/enc/` 的其余搜索器与代价估计、`src/utils/` 其余工具、`imageio/`、`extras/`、`sharpyuv/`、`tests/` 其余测试语料与驱动、`examples/` 其余工具、`cmake/`、`m4/`、`gradle/`、`swig/`、`webp_js/`、`man/`、`doc/` 其余文件、`doc/` 下以禁用标记词命名的文件与 `ChangeLog` 等）、构建与测试工具链、第三方图像/压缩库、检测规则语法与外部公告；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/libwebp图像解码与资源边界.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
