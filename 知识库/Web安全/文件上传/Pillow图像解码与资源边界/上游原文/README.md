# 上游原文说明：Pillow 13.0.0

本目录保存从 `python-pillow/Pillow` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 Pillow、Python、C 编译器、图像处理库或其任何依赖，未运行任何解码、转换、测试或探测，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/python-pillow/Pillow>
- 标签：`13.0.0`（轻量标签，无独立 tag 对象，`git cat-file -t 13.0.0` 返回 `commit`）
- 解引用提交：`293218ad059d994baf1777d882911bed6a49704a`
- 提交作者：Hugo van Kemenade <1324225+hugovk@users.noreply.github.com>
- 作者与提交时间：`2026-10-16T22:05:55+02:00`
- 提交消息：`13.0.0 version bump`
- 取得与归档日期：2026-12-22
- 许可：根目录 `LICENSE` 为 MIT-CMU 许可正文（30 行、1,457 字节，含 Secret Labs AB、Fredrik Lundh 与 Jeffrey 'Alex' Clark 等版权声明）；`docs/COPYING` 为 32 行、1,475 字节的许可说明；`README.md`、`.github/SECURITY.md` 等保留上游原文，未改动任何字符。

固定提交下仓库共 1805 个 blob（另有 1 个 gitlink `wheels/multibuild`），合计 73,171,837 字节、772,735 行；本目录归档其中 90 个文件，共 1,683,854 字节、52,155 行；其余 1715 个 blob 路径仅登记未复制，范围见下一节。

## 选取与排除

选取原则是保留“包入口与插件注册 → 通用装载循环 → 解压炸弹与缩放/运算边界 → 格式插件头部解析 → 元数据与安全文档 → C 层存储与解码器溢出检查 → 相关测试文本”链条上可直接引用的源码、文档、测试与元数据；同一仓库中体量很大的测试图像与字体、第三方源码、发布说明、CI 与打包脚本、示例文档不复制，仅登记路径。

未归档的 1715 个 blob 路径按顶层目录分布为：`Tests/` 1274 个（主要为 `Tests/images/` 与 `Tests/fonts/` 下的图像与字体）；`src/` 166 个（`src/libImaging/` 80 个、`src/PIL/` 65 个、`src/thirdparty/` 11 个、`src/Tk/` 2 个，以及 `_imagingft.c`、`_imagingmorph.c`、`_imagingtk.c`、`display.c`、`encode.c`、`map.c`、`outline.c`、`path.c` 等 8 个单文件）；`docs/` 165 个（`docs/releasenotes/` 73 个、`docs/reference/` 32 个、`docs/handbook/` 27 个、`docs/example/` 9 个、`docs/installation/` 7 个、`docs/resources/` 7 个，以及 `docs/` 根下 10 个）；`.github/` 33 个（其中 `workflows/` 20 个）；`wheels/` 23 个；仓库根目录 14 个（`.clang-format`、`.editorconfig`、`.git-blame-ignore-revs`、`.gitignore`、`.gitmodules`、`.pre-commit-config.yaml`、`.readthedocs.yml`、`AGENTS.md`、`CHANGES.rst`、`RELEASING.md`、`codecov.yml`、`conftest.py`、`selftest.py`、`tox.ini`）；`checks/` 16 个；`depends/` 10 个；`.ci/` 7 个；`winbuild/` 4 个；`patches/` 2 个；`_custom_build/` 1 个。

未归档部分与主文的关系：`Tests/images/` 等测试资产是测试文本引用的二进制输入，未归档，因此专题不能核对测试样本的实际尺寸与内容；`src/libImaging/` 中被 C 解码器调用的底层库（libjpeg、libtiff、libwebp、openjpeg、lcms2 等）以系统或捆绑库形式存在，不在本仓库树内；`src/thirdparty/`、`wheels/`、`depends/`、`winbuild/` 与 `.github/workflows/` 属于构建、打包与 CI 资产，未纳入静态机制分析。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与构建/版本元数据 | 9 | 63050 | 1734 |
| PIL 核心装载与元数据 | 16 | 322770 | 9706 |
| 格式插件解析边界 | 24 | 438451 | 13174 |
| C 层解码与资源实现 | 16 | 438418 | 15018 |
| 测试文本 | 17 | 364509 | 10928 |
| 文档与许可 | 8 | 56656 | 1595 |
| 合计 | 90 | 1683854 | 52155 |

六个分组合计 90 个文件、1,683,854 字节、52,155 行；单文件最大 `src/PIL/Image.py`（153,846 字节、4,390 行），全部小于 5 MB。归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件；90 个文件全部为 LF 换行、无 CR，全部以 LF 结尾，且均为 UTF-8 文本、不含 NUL 字节。归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,310 字节，自身 SHA-256 为 `b83d5fe6d9eddd0cdb9773e1007eb4832c624a0568728a5713f31e7cd208068d`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `pillow-13.0.0/src/PIL/Image.py`；首行为 `2780443505bc7e4a5a4e0183546c7df8e25482e7eef39b39d56391f444dd2313  pillow-13.0.0/.gitattributes`，末行为 `56ae46b560402cebce0ee4e5adf6bc5cd5965c471aed517a4546d8867cd91001  pillow-13.0.0/src/libImaging/ZipDecode.c`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `pillow-13.0.0/`）、字节数与行数；行数按 `splitlines()` 口径统计。


### 根目录与构建/版本元数据（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 1457 | 30 |
| `README.md` | 6069 | 115 |
| `pyproject.toml` | 7062 | 239 |
| `setup.py` | 41392 | 1130 |
| `MANIFEST.in` | 886 | 48 |
| `Makefile` | 4699 | 144 |
| `.gitattributes` | 45 | 3 |
| `.github/SECURITY.md` | 1353 | 21 |
| `src/PIL/_version.py` | 87 | 4 |


### PIL 核心装载与元数据（16 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/PIL/__init__.py` | 2035 | 87 |
| `src/PIL/Image.py` | 153846 | 4390 |
| `src/PIL/ImageFile.py` | 30240 | 944 |
| `src/PIL/ImageMode.py` | 2395 | 85 |
| `src/PIL/ImagePalette.py` | 10096 | 314 |
| `src/PIL/ImageSequence.py` | 2317 | 89 |
| `src/PIL/ImageOps.py` | 27782 | 803 |
| `src/PIL/ImageMath.py` | 10338 | 314 |
| `src/PIL/ImageChops.py` | 7077 | 278 |
| `src/PIL/ImageCms.py` | 40163 | 1069 |
| `src/PIL/ExifTags.py` | 9918 | 383 |
| `src/PIL/TiffTags.py` | 17323 | 571 |
| `src/PIL/_binary.py` | 2613 | 115 |
| `src/PIL/_util.py` | 684 | 29 |
| `src/PIL/ContainerIO.py` | 4647 | 177 |
| `src/PIL/PaletteFile.py` | 1296 | 58 |


### 格式插件解析边界（24 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/PIL/PngImagePlugin.py` | 54151 | 1616 |
| `src/PIL/JpegImagePlugin.py` | 32038 | 913 |
| `src/PIL/GifImagePlugin.py` | 39604 | 1152 |
| `src/PIL/WebPImagePlugin.py` | 11105 | 352 |
| `src/PIL/TiffImagePlugin.py` | 88129 | 2410 |
| `src/PIL/BmpImagePlugin.py` | 20391 | 526 |
| `src/PIL/IcoImagePlugin.py` | 13817 | 418 |
| `src/PIL/PpmImagePlugin.py` | 12433 | 380 |
| `src/PIL/QoiImagePlugin.py` | 9020 | 248 |
| `src/PIL/PsdImagePlugin.py` | 8984 | 340 |
| `src/PIL/TgaImagePlugin.py` | 8088 | 295 |
| `src/PIL/SgiImagePlugin.py` | 6462 | 236 |
| `src/PIL/PcxImagePlugin.py` | 6444 | 237 |
| `src/PIL/DdsImagePlugin.py` | 19182 | 637 |
| `src/PIL/ImImagePlugin.py` | 11832 | 401 |
| `src/PIL/MpoImagePlugin.py` | 6997 | 211 |
| `src/PIL/Jpeg2KImagePlugin.py` | 14834 | 472 |
| `src/PIL/AvifImagePlugin.py` | 9419 | 299 |
| `src/PIL/BlpImagePlugin.py` | 16529 | 503 |
| `src/PIL/EpsImagePlugin.py` | 17133 | 494 |
| `src/PIL/IcnsImagePlugin.py` | 12479 | 406 |
| `src/PIL/FitsImagePlugin.py` | 5365 | 171 |
| `src/PIL/SpiderImagePlugin.py` | 10294 | 329 |
| `src/PIL/XbmImagePlugin.py` | 3721 | 128 |


### C 层解码与资源实现（16 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/_imaging.c` | 139661 | 5124 |
| `src/decode.c` | 26783 | 973 |
| `src/_webp.c` | 22730 | 788 |
| `src/_avif.c` | 27272 | 946 |
| `src/_imagingmath.c` | 9569 | 344 |
| `src/_imagingcms.c` | 41971 | 1512 |
| `src/libImaging/Imaging.h` | 22093 | 771 |
| `src/libImaging/Storage.c` | 23527 | 784 |
| `src/libImaging/ImagingUtils.h` | 1240 | 33 |
| `src/libImaging/ZipCodecs.h` | 1400 | 58 |
| `src/libImaging/ZipDecode.c` | 10785 | 301 |
| `src/libImaging/GifDecode.c` | 9576 | 285 |
| `src/libImaging/JpegDecode.c` | 10425 | 316 |
| `src/libImaging/TiffDecode.c` | 27730 | 905 |
| `src/libImaging/BcnDecode.c` | 28252 | 906 |
| `src/libImaging/Resample.c` | 35404 | 972 |


### 测试文本（17 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `Tests/test_decompression_bomb.py` | 3822 | 110 |
| `Tests/test_imagefile.py` | 15380 | 481 |
| `Tests/test_image.py` | 42109 | 1266 |
| `Tests/test_core_resources.py` | 5995 | 192 |
| `Tests/test_file_png.py` | 33711 | 950 |
| `Tests/test_file_apng.py` | 30077 | 874 |
| `Tests/test_file_jpeg.py` | 45420 | 1174 |
| `Tests/test_file_gif.py` | 46951 | 1527 |
| `Tests/test_file_webp.py` | 10257 | 295 |
| `Tests/test_file_webp_metadata.py` | 4973 | 164 |
| `Tests/test_file_tiff.py` | 37644 | 1069 |
| `Tests/test_file_tiff_metadata.py` | 19606 | 584 |
| `Tests/test_file_mpo.py` | 11836 | 400 |
| `Tests/test_image_convert.py` | 9566 | 375 |
| `Tests/test_imageops.py` | 23291 | 715 |
| `Tests/test_imagemath_lambda_eval.py` | 15319 | 534 |
| `Tests/test_imagemath_unsafe_eval.py` | 8552 | 218 |


### 文档与许可（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `docs/reference/limits.rst` | 966 | 34 |
| `docs/reference/Image.rst` | 14654 | 499 |
| `docs/reference/ImageFile.rst` | 1617 | 79 |
| `docs/reference/ImageOps.rst` | 3630 | 63 |
| `docs/reference/ImageMath.rst` | 5904 | 171 |
| `docs/reference/ImageCms.rst` | 13916 | 396 |
| `docs/handbook/security.rst` | 14494 | 321 |
| `docs/COPYING` | 1475 | 32 |

<!-- kb-navigation:start -->

- [pillow-13.0.0/](pillow-13.0.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
