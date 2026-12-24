# 拆解注释索引：Pillow 图像解码与资源边界

本目录包含五篇逐段拆解注释，对 Pillow 标签 `13.0.0`（轻量标签，直接指向提交 `293218ad059d994baf1777d882911bed6a49704a`，提交日期 2026-10-16）的入口嗅探、资源上限、格式插件、元数据解析、C 层溢出检查与测试文本做原文节选和导读。五篇共 120 处节选，覆盖 40 个归档文件，全部节选由构建脚本从 `上游原文/pillow-13.0.0/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Pillow、Python、C 编译器或其任何依赖，未运行任何解码、转换、测试或探测，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-入口嗅探插件注册与装载注释.md](01-入口嗅探插件注册与装载注释.md) | 25 | 3 | `src/PIL/__init__.py` L18-L87（节选 18-24、27-75、78-87）<br>`src/PIL/Image.py` L215-L3923（节选 215-228、245-270、327-405、408-427、430-472、475-497、504-526、681-694、3600-3665、3667-3671、3673-3702、3704-3730、3838-3858、3861-3873、3903-3923）<br>`src/PIL/ImageFile.py` L52-L745（节选 52-69、118-178、287-294、296-330、377-446、448-458、713-745） |
| [02-资源上限缩放与环境调节注释.md](02-资源上限缩放与环境调节注释.md) | 24 | 5 | `src/PIL/Image.py` L74-L4045（节选 74-85、1107-1114、1183-1206、1392-1412、2371-2440、2882-2921、3577-3597、4013-4045）<br>`src/PIL/ImageMode.py` L22-L64（节选 22-64）<br>`src/PIL/ImageOps.py` L61-L658（节选 61-89、96-187、299-333、371-387、390-429、511-540、566-658）<br>`src/PIL/ImageMath.py` L30-L314（节选 30-52、54-97、198-236、239-264、267-314）<br>`Tests/test_decompression_bomb.py` L11-L110（节选 11-49、51-79、82-110） |
| [03-格式插件解析边界注释.md](03-格式插件解析边界注释.md) | 27 | 7 | `src/PIL/PngImagePlugin.py` L75-L886（节选 75-115、154-160、243-262、394-419、433-448、461-480、619-652、872-886）<br>`src/PIL/JpegImagePlugin.py` L74-L477（节选 74-118、199-246、343-413、422-437、439-477）<br>`src/PIL/GifImagePlugin.py` L106-L410（节选 106-127、179-218、274-303、364-410）<br>`src/PIL/WebPImagePlugin.py` L22-L173（节选 22-56、59-107、159-173）<br>`src/PIL/TiffImagePlugin.py` L899-L1553（节选 899-983、1211-1241、1266-1317、1352-1373、1517-1553）<br>`src/PIL/IcoImagePlugin.py` L243-L268（节选 243-268）<br>`src/PIL/QoiImagePlugin.py` L21-L41（节选 21-41） |
| [04-元数据与安全配置注释.md](04-元数据与安全配置注释.md) | 20 | 10 | `src/PIL/Image.py` L1576-L4291（节选 1576-1628、1630-1671、4054-4097、4139-4165、4231-4291）<br>`src/PIL/ExifTags.py` L354-L359（节选 354-359）<br>`src/PIL/ImageCms.py` L228-L478（节选 228-265、457-478）<br>`src/PIL/JpegImagePlugin.py` L520-L547（节选 520-547）<br>`src/PIL/ImageOps.py` L745-L803（节选 745-803）<br>`docs/reference/Image.rst` L46-L394（节选 46-66、386-394）<br>`docs/reference/ImageMath.rst` L34-L90（节选 34-60、77-90）<br>`docs/reference/limits.rst` L1-L34（节选 1-34）<br>`docs/handbook/security.rst` L42-L203（节选 42-62、134-146、157-163、194-203）<br>`.github/SECURITY.md` L1-L21（节选 1-21） |
| [05-C层内存溢出与测试证据注释.md](05-C层内存溢出与测试证据注释.md) | 24 | 19 | `src/libImaging/Storage.c` L44-L524（节选 44-51、493-524）<br>`src/decode.c` L203-L243（节选 203-243）<br>`src/libImaging/ZipDecode.c` L42-L90（节选 42-90）<br>`src/libImaging/TiffDecode.c` L273-L483（节选 273-296、354-390、451-483）<br>`src/libImaging/Resample.c` L241-L273（节选 241-273）<br>`src/libImaging/JpegDecode.c` L131-L153（节选 131-153）<br>`src/libImaging/GifDecode.c` L58-L90（节选 58-90）<br>`src/_imaging.c` L4612-L4913（节选 4612-4658、4660-4686、4902-4913）<br>`src/libImaging/ImagingUtils.h` L1-L33（节选 1-33）<br>`Tests/test_imagefile.py` L213-L254（节选 213-254）<br>`Tests/test_file_webp.py` L204-L223（节选 204-223）<br>`Tests/test_file_apng.py` L164-L188（节选 164-188）<br>`Tests/test_file_tiff_metadata.py` L487-L535（节选 487-535）<br>`Tests/test_file_png.py` L367-L419（节选 367-419）<br>`Tests/test_file_jpeg.py` L567-L584（节选 567-584）<br>`Tests/test_file_mpo.py` L259-L265（节选 259-265）<br>`Tests/test_imagemath_unsafe_eval.py` L57-L77（节选 57-77）<br>`Tests/test_core_resources.py` L168-L192（节选 168-192）<br>`LICENSE` L1-L30（节选 1-30） |
| 合计 | 120 | 40 | 五篇合计覆盖 40 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 40 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/pillow-13.0.0/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| 01 | 第 2、3、4 章 | 包入口版本与 `_plugins` 清单、`UnidentifiedImageError`、全局注册表、扩展名惰性导入、`preinit`/`init`、`_getdecoder`、`open` 嗅探循环、`ImageFile` 构造与 `tile` 解码循环、`_safe_read` 分块读取 |
| 02 | 第 5、12 章 | `MAX_IMAGE_PIXELS` 与解压炸弹 1 倍/2 倍阈值、`_crop` 绝对跨度、`convert` 量化、`resize`/`thumbnail`、`PILLOW_*` 环境变量、`ModeDescriptor`、`ImageOps` 的 LUT 与 contain/pad/fit、`ImageMath` 运算符与 `lambda_eval`/`unsafe_eval`、炸弹测试 |
| 03 | 第 6～10 章 | PNG 块流与文本内存预算、JPEG 标记段与 `SOF`/`draft`/截断 EOI、GIF 顺序帧与处置炸弹检查、WebP 头部尺寸与解码器前检查、TIFF 标签数据预算与帧链、ICO 双分支、QOI 头部 |
| 04 | 第 5、11、14 章 | `getxmp`/`getexif`、`Exif.load` 与 `get_ifd`、FUJIFILM MakerNote 长度校验、IFD 枚举、`ImageCmsProfile` 与 `getOpenProfile`、JPEG DPI 回填、`exif_transpose`、参考文档与安全手册条目 |
| 05 | 第 13、14、16 章 | `Storage.c`/`decode.c`/`ZipDecode.c`/`TiffDecode.c`/`Resample.c`/`JpegDecode.c`/`GifDecode.c` 的溢出与错误映射、`_imaging.c` 资源参数、`ImagingUtils.h` 宏、截断与炸弹测试、环境变量测试、根目录许可 |

主文第 1、2、16 章提供版本、归档取舍、总体架构与缺口，五篇注释分别覆盖主文第 3 至 14 章的核心源码与测试文本；[检测映射.md](../检测映射.md) 的 C1～C9 则把注释中的常量、错误码、预算与配置项转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行尾 `\r` 会被去除，其余字节与内容保持原样；因此如果要在本地复核，建议直接对 `上游原文/pillow-13.0.0/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、错误文本、常量值与分支描述都来自这一固定提交；在阅读 [上游原文/README.md](../上游原文/README.md) 时可以对照分组与体量说明，判断某个源文件是否完整归档。未归档的测试图片与 C 依赖库实现不在本专题内，涉及多帧、重采样与解码器的运行态行为只能做静态推演，未运行测试。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、9,310 字节，自身 SHA-256 为 `b83d5fe6d9eddd0cdb9773e1007eb4832c624a0568728a5713f31e7cd208068d`，首行为 `2780443505bc7e4a5a4e0183546c7df8e25482e7eef39b39d56391f444dd2313  pillow-13.0.0/.gitattributes`，末行为 `56ae46b560402cebce0ee4e5adf6bc5cd5965c471aed517a4546d8867cd91001  pillow-13.0.0/src/libImaging/ZipDecode.c`；用 `sha256sum -c` 或等价工具在 `上游原文/` 目录下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/pillow-13.0.0/` 读取 1-based 闭区间，逐行与代码块比较；本专题归档为 LF 换行且无 CR，构建脚本仅按行切分，若本地文件系统做了换行转换，应先统一换行再比较。
3. 核对节选数量与索引：五篇导语分别声明“节选 25 处”“节选 24 处”“节选 27 处”“节选 20 处”“节选 24 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；Markdown 自写文件均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `b83d5fe6…` 与 9,310 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 Pillow、Python 或任何依赖，未执行任何解析、解码、转换、测试或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-入口嗅探插件注册与装载注释.md](01-入口嗅探插件注册与装载注释.md)
- [02-资源上限缩放与环境调节注释.md](02-资源上限缩放与环境调节注释.md)
- [03-格式插件解析边界注释.md](03-格式插件解析边界注释.md)
- [04-元数据与安全配置注释.md](04-元数据与安全配置注释.md)
- [05-C层内存溢出与测试证据注释.md](05-C层内存溢出与测试证据注释.md)

<!-- kb-navigation:end -->
