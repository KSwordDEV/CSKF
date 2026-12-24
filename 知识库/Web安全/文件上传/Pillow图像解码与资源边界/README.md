# Pillow 图像解码与资源边界

本专题以 Python Pillow 仓库（标签 `13.0.0`，轻量标签直接指向提交 `293218ad059d994baf1777d882911bed6a49704a`，提交日期 2026-10-16）为样本，拆解从不可信图像字节进入 `Image.open()` 到像素数据、元数据与运算结果返回的完整机制链路：包入口 `_plugins` 与全局注册表、扩展名惰性导入与 `preinit()`/`init()`、按前 16 字节前缀的格式嗅探、`ImageFile` 的 `tile` 解码循环与 `_safe_read`、`MAX_IMAGE_PIXELS` 解压炸弹阈值与 1 倍警告/2 倍错误、PNG 文本块与 zlib 解压上限、JPEG 标记段/`SOF`/`draft`/截断 EOI、GIF 多帧与处置炸弹检查、APNG/WebP 画布边界、TIFF 标签数据预算与 IFD 帧链、其他格式插件的头部检查、EXIF/XMP/ICC 元数据解析、`ImageOps`/`ImageMath` 运算放大与 `unsafe_eval` 风险、C 层 `Storage.c`/`decode.c`/`ZipDecode.c`/`TiffDecode.c`/`Resample.c` 等的溢出保护，以及测试文本与安全手册中的静态证据。重点不在于“如何用 Pillow 处理图片”，而在于“不可信图像进入这层层机关时，哪些限制由 Python 层提供，哪些由 C 层整数检查、底层 C 库、配置开关或调用方约定承担，哪些观测点只能通过异常、警告、日志或外部埋点获得”。

内容全部来自公开仓库固定提交的源码、文档、测试与元数据文本的静态阅读和本地哈希校验。未安装、未编译、未启动或执行 Pillow、Python、C 编译器、libjpeg、libtiff、libwebp、libavif、openjpeg、lcms2、Ghostscript 或任何依赖；未运行任何图像解析、解码、加载、转换、保存、重采样、测试或探测；未启动任何服务、隔离验证环境或网络探测。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、插件注册与 `Image.open` 嗅探、`ImageFile` 装载循环与截断容错、解压炸弹与像素预算、PNG、JPEG、GIF/APNG/WebP、TIFF/MPO、其他格式插件、EXIF/XMP/ICC 元数据、`ImageOps`/`ImageMath`/`convert`、C 层溢出检查、测试文本证据、检测衔接与已知缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-入口嗅探插件注册与装载注释.md](拆解注释/01-入口嗅探插件注册与装载注释.md) | 包入口版本与 `_plugins` 清单、`UnidentifiedImageError`、全局注册表、扩展名惰性导入、`preinit`/`init`、`_getdecoder`、`open` 嗅探循环、`ImageFile` 构造与 `tile` 解码循环、`_safe_read`（25 处节选） |
| [拆解注释/02-资源上限缩放与环境调节注释.md](拆解注释/02-资源上限缩放与环境调节注释.md) | `MAX_IMAGE_PIXELS` 与炸弹 1 倍/2 倍阈值、`_crop` 绝对跨度、`convert` 量化、`resize`/`thumbnail`、`PILLOW_*` 环境变量、`ModeDescriptor`、`ImageOps` 的 LUT 与 `contain`/`pad`/`fit`、`ImageMath` 运算符与 `lambda_eval`/`unsafe_eval`、炸弹测试（24 处节选） |
| [拆解注释/03-格式插件解析边界注释.md](拆解注释/03-格式插件解析边界注释.md) | PNG 块流与文本内存预算、JPEG 标记段与 `SOF`/`draft`/截断 EOI、GIF 顺序帧与处置炸弹检查、WebP 头部尺寸与解码器前检查、TIFF 标签数据预算与帧链、ICO 双分支、QOI 头部（27 处节选） |
| [拆解注释/04-元数据与安全配置注释.md](拆解注释/04-元数据与安全配置注释.md) | `getxmp`/`getexif`、`Exif.load` 与 `get_ifd`、FUJIFILM MakerNote 长度校验、IFD 枚举、`ImageCmsProfile` 与 `getOpenProfile`、JPEG DPI 回填、`exif_transpose`、参考文档与安全手册条目（20 处节选） |
| [拆解注释/05-C层内存溢出与测试证据注释.md](拆解注释/05-C层内存溢出与测试证据注释.md) | `Storage.c`/`decode.c`/`ZipDecode.c`/`TiffDecode.c`/`Resample.c`/`JpegDecode.c`/`GifDecode.c` 的溢出与错误映射、`_imaging.c` 资源参数、`ImagingUtils.h` 宏、截断与炸弹测试、环境变量测试、根目录许可（24 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `13.0.0`（轻量标签）与提交 `293218ad…`、MIT-CMU 许可、选取与排除范围、6 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `pillow-13.0.0/src/PIL/Image.py`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Pillow图像解码与资源边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游为 `python-pillow/Pillow` 标签 `13.0.0`（轻量标签，`git cat-file -t 13.0.0` 返回 `commit`，解引用提交 `293218ad059d994baf1777d882911bed6a49704a`，提交作者 Hugo van Kemenade，作者与提交时间 `2026-10-16T22:05:55+02:00`，提交消息 `13.0.0 version bump`，取得日期 2026-12-22）；根目录 `LICENSE` 为 MIT-CMU 许可正文（30 行、1,457 字节），`docs/COPYING` 为 32 行、1,475 字节；固定提交下仓库共 1805 个 blob 加 1 个 gitlink `wheels/multibuild`、73,171,837 字节、772,735 行，专题归档 90 个文件、1,683,854 字节、52,155 行，未归档 1715 个 blob 仅登记；90 个文件分组为根目录与构建/版本元数据 9 个、PIL 核心装载与元数据 16 个、格式插件解析边界 24 个、C 层解码与资源实现 16 个、测试文本 17 个、文档与许可 8 个；单文件最大 `src/PIL/Image.py`（153,846 字节、4,390 行）；整体链路为“包入口与全局注册表 → `Image.open` 前缀嗅探 → 插件 `_open` 头部解析 → 炸弹检查 → `ImageFile.load` 的 `tile` 解码循环 → C 解码器/重采样 → 元数据与 Ops”。
2. 读第 3～4 章，对照 [01 注释](拆解注释/01-入口嗅探插件注册与装载注释.md)：`src/PIL/__init__.py` 的 `_plugins` 列出 47 个插件名，`UnidentifiedImageError` 继承 `OSError` 并提示 PNG 截断开关；`Image.py` 的 `ID`/`OPEN`/`MIME`/`SAVE`/`SAVE_ALL`/`EXTENSION`/`DECODERS`/`ENCODERS` 是模块级可变字典，注册函数无隔离；`_EXTENSION_PLUGIN` 支持扩展名惰性导入，`preinit()` 导入 5 个常见插件，`init()` 遍历全部插件；`open()` 读取 16 字节前缀，`_open_core` 以 `accept(prefix)` 与工厂返回对象识别格式并对 `im.size` 检查炸弹，最终失败抛 `UnidentifiedImageError`；`ImageFile` 构造把 `IndexError`/`TypeError`/`KeyError`/`EOFError`/`struct.error` 包装为 `SyntaxError`，`load()` 排序 `tile`、分块读取、按 `LOAD_TRUNCATED_IMAGES` 决定截断或报错，`_safe_read` 在短读时抛 `OSError("Truncated File Read")`。
3. 读第 5 章与第 12 章，对照 [02 注释](拆解注释/02-资源上限缩放与环境调节注释.md)：`MAX_IMAGE_PIXELS = int(1024 * 1024 * 1024 // 4 // 3)` 即 89,478,485 像素，`_decompression_bomb_check` 在 `> MAX_IMAGE_PIXELS` 时发 `DecompressionBombWarning`、`> 2 * MAX_IMAGE_PIXELS` 时抛 `DecompressionBombError`，`error_only=True` 只抛错不告警，`MAX_IMAGE_PIXELS=None` 直接返回；触发点包括 `Image.open`、`_crop`、WebP 解码器创建前、GIF 扩展帧与处置区域、ICO 分支、MPO `seek`、TIFF `load_prepare`、APNG 帧处置；`PILLOW_ALIGNMENT`/`PILLOW_BLOCK_SIZE`/`PILLOW_BLOCKS_MAX` 在导入时解析并告警非法值；`resize` 白名单与 `reducing_gap`、`thumbnail` 的 `draft` 联动、`ImageOps` 的 LUT 与 `contain`/`pad`/`fit`、`ImageMath` 的 `_Operand`/`apply`/`lambda_eval`/`unsafe_eval` 均只做静态描述。
4. 读第 6～10 章，对照 [03 注释](拆解注释/03-格式插件解析边界注释.md)：PNG 的 `MAX_TEXT_CHUNK = ImageFile.SAFEBLOCK`（1 MiB）与 `MAX_TEXT_MEMORY = 64 * MAX_TEXT_CHUNK`（64 MiB）、`_safe_zlib_decompress` 的 `unconsumed_tail` 检查、`ChunkStream.verify` 的 CRC 与截断处理；JPEG 的 `_accept` 三字节魔数、`SOF` 的位深/通道限制、`draft` 的 1/2/4/8 缩放选择与 `load_read` 的单次 EOI 注入；GIF 的顺序 `_seek`、越界帧与处置 `dispose_size` 的炸弹检查；WebP 的 VP8/VP8X/VP8L 尺寸解析、解码器创建前的 `error_only` 检查与整文件读入内存；TIFF 的 `_tag_data_limit`/`_tag_data_remaining` 跨帧预算、IFD 循环检测与 `MAX_SAMPLESPERPIXEL`；ICO 的 PNG/DIB 双分支、QOI 的最小头部解析。
5. 读第 11 章与第 14 章，对照 [04 注释](拆解注释/04-元数据与安全配置注释.md)：`getxmp` 依赖 `defusedxml` 并剥离尾空字节；`getexif` 从 `info["exif"]`、raw profile 与 TIFF 标签三路取值，缺 Orientation 时用 XMP 正则回填；`Exif.load` 去掉一个或两个 `Exif\0\0` 头，空数据短路；`get_ifd` 对 FUJIFILM MakerNote 做长度校验并告警 `Possibly corrupt EXIF MakerNote data...`；`ImageCmsProfile` 支持路径/流/核心对象三种输入，`getOpenProfile` 把异常转为 `PyCMSError`；`exif_transpose` 在转置后同步清理 EXIF/XMP 方向；参考文档与安全手册给出 `MAX_IMAGE_PIXELS`、`WARN_POSSIBLE_FORMATS`、`limits.rst` 内部/格式限制、STRIDE 的 S-1/S-2/D-1/D-3/E-3 与 `.github/SECURITY.md` 要点。
6. 读第 13 章与第 16 章，对照 [05 注释](拆解注释/05-C层内存溢出与测试证据注释.md)：`Storage.c` 的 `xsize > (INT_MAX / 4) - 1` 与 `ysize > INT_MAX / linesize` 检查；`decode.c` 的 tile extents 校验与 `state->bits` 行缓冲溢出检查；`ZipDecode.c` 的 `INT_MAX - 1` 与双缓冲分配；`TiffDecode.c` 的 RGBA/tile/strip 溢出检查；`Resample.c` 的系数表 `outSize > INT_MAX / (ksize * sizeof(double))` 检查；`JpegDecode.c` 的 `setjmp`/`longjmp` 与 `IMAGING_CODEC_BROKEN`；`GifDecode.c` 的码宽 0～12 检查；`_imaging.c` 的 `set_alignment`/`set_block_size`/`set_blocks_max` 与方法表；测试文本固定了截断、炸弹、WebP 预检、APNG 处置、TIFF 标签预算、MPO `seek`、`unsafe_eval` 名称拒绝与环境变量告警的预期；根目录 `LICENSE` 为 MIT-CMU 正文。
7. 读 [检测映射.md](检测映射.md)。先看开头的“未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则”声明，再按第 1～3 节核对观测层次、配置字段与输出判据，按第 4 节 C1～C9 行为链检查每类的静态依据、观测方向与盲区，按第 5 节整理审计字段与指标。第 6 节仅是查询与验证方向的文字草稿，不是可部署规则；第 7 节的隔离验证设计未执行。
8. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验 90 个文件；仅登记未复制的 1715 个路径、外部 C 库与 Ghostscript、未归档测试资产与版本差异见[来源说明](../../../参考资料/来源说明/红队与对抗/Pillow图像解码与资源边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `python-pillow/Pillow` 标签 `13.0.0`（轻量标签，直接指向提交 `293218ad059d994baf1777d882911bed6a49704a`，提交日期 2026-10-16）的 90 个选定文件（根目录与构建/版本元数据 9 个；PIL 核心装载与元数据 16 个；格式插件解析边界 24 个；C 层解码与资源实现 16 个；测试文本 17 个；文档与许可 8 个），共 1,683,854 字节、52,155 行，单文件最大 `src/PIL/Image.py`（153,846 字节、4,390 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,310 字节，SHA-256 为 `b83d5fe6d9eddd0cdb9773e1007eb4832c624a0568728a5713f31e7cd208068d`，首行为 `2780443505bc7e4a5a4e0183546c7df8e25482e7eef39b39d56391f444dd2313  pillow-13.0.0/.gitattributes`，末行为 `56ae46b560402cebce0ee4e5adf6bc5cd5965c471aed517a4546d8867cd91001  pillow-13.0.0/src/libImaging/ZipDecode.c`）。行号均相对 `上游原文/pillow-13.0.0/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节，10,091 汉字不含代码块）、五篇逐段注释（共 120 处上游原文精确节选，覆盖 40 个文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支、消息与差异均来自上述文件；所有解析、炸弹检查、截断容错、多帧合成、元数据解析、重采样与 C 层内存安全语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 Pillow、Python、C 编译器、libjpeg、libtiff、libwebp、libavif、openjpeg、lcms2、Ghostscript、测试套件或任何图像载荷，未执行任何解析、解码、加载、转换、保存、重采样、测试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象，以及本地文件哈希与 Markdown 自检）。
- 已知缺口：未选的 1715 个 blob（`Tests/` 1274 个测试图像与字体、`src/` 166 个未选源文件、`docs/` 165 个发布说明与参考页、`.github/` 33 个、`wheels/` 23 个、`checks/` 16 个、`depends/` 10 个、根目录 14 个、`.ci/`/`winbuild/`/`patches/`/`_custom_build/` 等）未归档或未逐文件核对；`Tests/images/` 测试样本、未选 C 解码器（如 `FliDecode.c`、`PcdDecode.c`、`RawDecode.c` 等）与外部 C 库/Ghostscript 的实现未读取；已归档文件中若干行含上游自带标记词（如 `src/PIL/Image.py` L634、`src/PIL/ImageFile.py` L376、`src/PIL/PngImagePlugin.py` L457 等），已避开节选与引用；上游历史版本未做 diff，版本判断仅限当前 `13.0.0` 快照。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/Pillow图像解码与资源边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/python-pillow/Pillow>，标签 `13.0.0`（轻量标签，`git cat-file -t 13.0.0` 返回 `commit`，解引用提交 `293218ad059d994baf1777d882911bed6a49704a`，提交作者 Hugo van Kemenade `<1324225+hugovk@users.noreply.github.com>`，作者与提交时间 `2026-10-16T22:05:55+02:00`，提交消息 `13.0.0 version bump`），取得日期 2026-12-22。根目录 `LICENSE` 为 MIT-CMU 许可正文（30 行、1,457 字节，含 Secret Labs AB、Fredrik Lundh、Jeffrey 'Alex' Clark 等版权声明与许可、免责条款）；`docs/COPYING` 为 32 行、1,475 字节的许可说明；`src/PIL/_version.py` 为 7 行、87 字节，`__version__ = "13.0.0"`。`README.md`、`.github/SECURITY.md`、`docs/handbook/security.rst`、`docs/reference/limits.rst` 等保留上游原文，未改动任何字符。
- 归档：`上游原文/pillow-13.0.0/` 共 90 个文件、1,683,854 字节、52,155 行，单文件最大 `src/PIL/Image.py`（153,846 字节、4,390 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；90 个文件全部为 LF 换行、无 CR、以 LF 结尾，均为 UTF-8 文本、不含 NUL。
- 仅登记未复制：1715 个未选 blob（测试图像与字体、未选 C 源文件与头文件、第三方源码、发布说明、CI 与打包资产等）、外部依赖（libjpeg、libtiff、libwebp、libavif、openjpeg、lcms2、zlib、Ghostscript 等）以及构建/测试工具链；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/Pillow图像解码与资源边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 MIT-CMU 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Pillow图像解码与资源边界.md)。

## 相邻目录

- 上级导航：[文件上传](../README.md)、[Web安全](../../README.md)
- 相邻专题：[libarchive 归档解析与提取边界](../libarchive归档解析与提取边界/README.md)（同为不可信容器/文件格式解析的资源与边界问题，可与 PNG/TIFF 块与标签预算对照）
- 相邻专题：[RE2 正则引擎与线性时间匹配边界](../../编码与解析/RE2正则引擎与线性时间匹配边界/README.md)（同为解析器输入边界与错误文本可观测性主题，可与格式嗅探与拒绝路径对照）
- 相邻专题：[PyYAML 解析与标签构造边界](../../编码与解析/PyYAML解析与标签构造边界/README.md)（同为不可信文本解析与构造面边界，可与元数据解析与表达式求值对照）
- 相邻专题：[Jinja 模板渲染与沙箱边界](../../模板与反序列化/Jinja模板渲染与沙箱边界/README.md)（同为模板/表达式求值与沙箱边界，可与 `ImageMath.unsafe_eval` 风险对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
