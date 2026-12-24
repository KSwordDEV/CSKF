# 上游原文说明：nanopb 0.4.9.3

本目录保存从 `nanopb/nanopb` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释索引](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 nanopb、protoc、CMake、Bazel、SCons、C 编译器或任何依赖，未运行任何生成、编译、编码、解码或测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/nanopb/nanopb>
- 标签：`nanopb-0.4.9.3`（annotated tag，`git cat-file -t refs/tags/nanopb-0.4.9.3` 返回 `tag`）
- 标签对象：`bd0de7eeb45290fa522bf18e61fc4b2ae72757fc`
- 标签者：`Petteri Aimonen <jpa@git.mail.kapsi.fi>`
- 标签时间：时间戳 `1794397769 +0200`（`2026-11-11T13:49:29+02:00`，UTC `2026-11-11T11:49:29+00:00`）
- 标签消息：`v0.4.9.3`；标签对象中未见 PGP 签名段，签名未验证
- 解引用提交：`93550bb52a6216a7396d0a168a42b3a88223d811`
- 提交树：`863d3231db253cfd22bcb7f27d9be0a3c4cf5562`；父提交：`05a31ef6127fae6d52cd576a4397fc4c1e6e9319`
- 作者与作者时间：`Petteri Aimonen <jpa@git.mail.kapsi.fi>`，时间戳 `1794397757 +0200`（`2026-11-11T13:49:17+02:00`，UTC `2026-11-11T11:49:17+00:00`）
- 提交者与提交时间：`Petteri Aimonen <jpa@git.mail.kapsi.fi>`，时间戳 `1794397757 +0200`（`2026-11-11T13:49:17+02:00`，UTC `2026-11-11T11:49:17+00:00`）
- 提交主题：`Publishing nanopb-0.4.9.3`
- 取得与归档日期：2026-12-23
- 版本声明：`pb.h` L78 定义 `NANOPB_VERSION "nanopb-0.4.9.3"`；`CMakeLists.txt` L3 的 project 版本为 `0.4.9.3`；`MODULE.bazel` L3 的模块版本为 `0.4.9.3`；`conanfile.py` 的 `version = "0.4.9.3"`；`CHANGELOG.txt` L1 标题为 `nanopb-0.4.9.3 (2026-11-11)`；`docs/migration.md` L9 同样标注 `Nanopb-0.4.9.3 (2026-11-11)`；`library.json` 使用 `"version": "0.4.93"`，与其它元数据的四段式写法不同，属于上游元数据差异
- 许可：根目录 `LICENSE.txt`（20 行、898 字节）为 zlib 风格三条款文本，版权行 `Copyright (c) 2011 Petteri Aimonen <jpa at nanopb.mail.kapsi.fi>`；`conanfile.py` 标注 `license = "zlib"`；`BUILD.bazel` L16 标注 `licenses(["notice"])`。许可要求保留版权与许可声明、不得谎称原创、修改版须明确标识且不得移除声明；所选文件保持原样，未改动任何字符

固定提交下仓库对象树共 655 个树条目，全部为 blob 类型，其中 651 个普通文件 blob（mode `100644`）与 4 个符号链接（mode `120000`）、0 个 gitlink。651 个普通文件中 10 个含 CR、9 个为空文件、0 个不小于 5 MB、9 个不是合法 UTF-8、33 个无末尾换行（原始字节不以换行字节结尾）、12 个文件共 37 行含上游自带的禁用字面量；按“无 CR、非空、小于 5 MB、合法 UTF-8”筛选后的合规候选为 630 个（其中 14 个无末尾换行）。本目录归档其中 90 个文件，共 694,745 字节、18,206 行；其余 540 个合规候选路径仅登记未复制，另有 21 个非合规普通文件未进入候选，4 个符号链接也未归档（`spm_headers/nanopb/pb.h`、`pb_common.h`、`pb_decode.h`、`pb_encode.h`）。单文件最大为 `generator/nanopb_generator.py`（118,619 字节、2,835 行）。

## 选取与排除

选取原则是覆盖“公共头与字段描述符 → 迭代与 UTF-8 校验 → 编码器与解码器 → 生成器与选项协议 → 官方文档 → 示例与构建辅助 → 字段约束测试 → 许可与版本元数据”这条静态分析链路。六个分组为：根目录、许可与构建元数据 19 个（`README.md`、`LICENSE.txt`、`AUTHORS.txt`、`CHANGELOG.txt`、`CONTRIBUTING.md`、`BUILD.bazel`、`CMakeLists.txt`、`MODULE.bazel`、`Package.swift`、`build.py`、`conanfile.py`、`library.json`、`pb.h`、`pb_common.c`、`pb_common.h`、`pb_decode.c`、`pb_decode.h`、`pb_encode.c`、`pb_encode.h`）；生成器与选项协议 15 个（`generator/nanopb_generator.py`、各平台启动脚本、`platformio_generator.py`、`generator/proto/nanopb.proto`、`descriptor.proto` 及 proto 构建文件）；官方文档 8 个（`docs/security.md`、`docs/concepts.md`、`docs/reference.md`、`docs/migration.md`、`docs/whats_new.md`、`docs/index.md`、`docs/bazel_build.md`、`docs/Makefile`）；示例程序 26 个（`simple` 4 个、`network_server` 8 个、`using_union_messages` 5 个、`cmake_relpath` 5 个、`cmake_simple` 4 个）；构建辅助与平台适配 4 个（`extra/FindNanopb.cmake`、`extra/nanopb.mk`、`extra/pb_syshdr.h`、`extra/script_wrappers/nanopb_generator.py.in`）；测试定义与测试源码 18 个（`tests/` 构建入口、全类型、fixed_count、field_size_16、message_sizes、max_depth、oneof、basic_stream、callbacks、common_unittests 与 decode_unittests 的代表文件）。

未选的 540 个合规候选按顶层位置分布如下（合计 540 个）：

| 顶层目录/位置 | 未选候选数 | 主要构成 |
| --- | ---: | --- |
| `tests/` | 464 | 其中 `regression/` 200 个、`fuzztest/` 16 个、`site_scons/` 12 个、`typename_mangling/` 10 个、`common/` 8 个，其余分布在 alltypes 变体、callbacks、enum、field_size、options、oneof、proto3 等数十个测试子目录 |
| `examples/` | 16 | `conan_dependency/` 6 个、`platformio/` 10 个 |
| `.github/` | 14 | 全部位于 `.github/workflows/` |
| `build-tests/` | 12 | CMake/PlatformIO 构建测试工程与生成脚本 |
| `extra/` | 8 | `extra/bazel/` 4 个、`extra/poetry/` 2 个、`extra/requirements.txt`、`extra/requirements_lock.txt` |
| 根目录 | 5 | `.bazelignore`、`.bazelversion`、`.gitattributes`、`.gitignore`、`MODULE.bazel.lock` |
| `spm-test/` | 5 | Swift/Objective-C 测试工程文件 |
| `tools/` | 5 | 工具脚本与配置 |
| `spm_headers/` | 4 | Swift 包公共头目录下的普通文件（4 个同名符号链接不计入候选） |
| `docs/` | 4 | `docs/feedback.html`、`docs/generator_flow.svg`、`docs/logo/logo.svg`、`docs/lsr.css` |
| `spm_resources/` | 1 | Swift 包资源文件 |
| `conan-wrapper/` | 1 | Conan 包装文件 |
| `zephyr/` | 1 | Zephyr 模块配置文件 |

未选的非合规普通文件共 21 个，原因分别为：9 个空文件（`WORKSPACE`、`extra/bazel/BUILD.bazel`、`generator/__init__.py`、`tests/site_scons/platforms/__init__.py`、`tests/site_scons/platforms/{avr,mips,mipsel,riscv64,stm32}/__init__.py`）；7 个同时含 CR 且不是合法 UTF-8 的二进制文件（`docs/logo/logo.png`、`logo16px.png`、`logo48px.png`、`tests/extra_fields/alltypes_with_extra_fields.pb`、`person_with_extra_field.pb`、`tests/fuzztest/corpus.zip`、`regressions.zip`）；3 个仅含 CR 的文本（`extra/nanopb-config-version.cmake.in`、`extra/nanopb-config.cmake`、`requirements.txt`）；2 个仅非合法 UTF-8 的二进制（`tests/fuzztest/sample_data/sample1.pb`、`sample2.pb`）。`tests/`、`examples/` 与构建测试的未归档内容不影响本专题对核心运行时、生成器约束与代表测试用例的文本核对，但完整测试语料、模糊测试样本、CMake/Bazel 全量构建组合与外部平台打包未复制，不能逐项核对。

本目录 90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件，并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核，0 个不匹配。90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部是合法 UTF-8；其中 2 个文件原始字节没有末尾换行（见下文专节），归档保留原始字节，未补换行、未转码、未改任何字符。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与构建元数据 | 19 | 223796 | 6163 |
| 生成器与选项协议 | 15 | 198150 | 4882 |
| 官方文档 | 8 | 130779 | 3061 |
| 示例程序 | 26 | 32107 | 1120 |
| 构建辅助与平台适配 | 4 | 22386 | 640 |
| 测试定义与测试源码 | 18 | 87527 | 2340 |
| 合计 | 90 | 694745 | 18206 |

六个分组合计 90 个文件、694,745 字节、18,206 行；单文件最大 `generator/nanopb_generator.py`（118,619 字节、2,835 行）。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。行数口径下，无末尾换行的文件不会因缺少末换行而少计最后一行：`examples/network_server/common.h` 计 9 行、`tests/oneof/oneof.proto` 计 32 行。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,704 字节，自身 SHA-256 为 `3ce3a7508cfd08d2bdb3302cd320c961be540db87a495347dec42878966ca45c`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `nanopb-0.4.9.3/CHANGELOG.txt`，UTF-8 无 BOM、LF 换行、末尾有换行，按路径 Unicode 码点（Python `sorted`）排序。首行为 `455b8cc9e7617e4bcd889a2664732215e681fc7b82ba5d5318e422bc9f03ef1c  nanopb-0.4.9.3/AUTHORS.txt`，末行为 `cb217d63051b636e0b81e09bd36ac6132d4ff01f4d1007bacfe2f97d6ab007dd  nanopb-0.4.9.3/tests/oneof/oneof.proto`；清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一归档文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 无末尾换行文件

90 个归档文件均为 LF 换行、无 CR，但其中 2 个文件的原始字节没有末尾换行；归档与 `SHA256SUMS.txt` 均按原始字节处理，未补换行、未转码。逐文件点名如下：

| 相对路径 | 字节数 | 行数 | 无末尾换行说明 | 归档 SHA-256 |
| --- | ---: | ---: | --- | --- |
| `examples/network_server/common.h` | 175 | 9 | 无末尾换行，末行后无换行字节，按原始字节保留 | `6774fd7579f0a234f7ad7855b9aa0ae92b6266b25ba98afe4631cb03ccaba527` |
| `tests/oneof/oneof.proto` | 589 | 32 | 无末尾换行，末行后无换行字节，按原始字节保留 | `cb217d63051b636e0b81e09bd36ac6132d4ff01f4d1007bacfe2f97d6ab007dd` |

`examples/network_server/common.h` 与 `tests/oneof/oneof.proto` 均不连接收代码、节选或任何自动排版操作；五篇注释中只有 04 对 `tests/oneof/oneof.proto` 节选 L1-32（覆盖到末行 `}`），`examples/network_server/common.h` 未被节选。若后续手工摘录这两个文件，应直接按行内容比较，不能依赖末尾换行。

## 标记词与禁用语汇说明

归档文件中有 5 个文件、共 14 行含上游自带的禁用字面量；按本专题的类别码记为：T1 大写待办词、T2 大写修复提示词、T5 注释起始符、T6 双符号分隔标记。归档中的这些行未在五篇注释中节选，自写文档也未引用原词：

| 归档文件 | 行号（类别） | 行数 |
| --- | --- | ---: |
| `docs/migration.md` | L428（T6） | 1 |
| `generator/nanopb_generator.py` | L1443（T6）；L2093（T6）；L2275（T6）；L2292（T6）；L2360（T6） | 5 |
| `generator/proto/google/protobuf/descriptor.proto` | L213（T1）；L459（T1）；L623（T1）；L644（T1）；L831（T1）；L958（T1） | 6 |
| `pb_decode.c` | L661（T2） | 1 |
| `tests/SConstruct` | L153（T1） | 1 |

全树扫描时另有 7 个未归档文件、23 行含禁用字面量，均不在本目录 90 个归档文件中，也不影响自写文档：`MODULE.bazel.lock` 7 行 T6（L91、L100、L105、L119、L128、L136、L145）；`docs/generator_flow.svg` L2 T5；`docs/logo/logo.png` L217、L349 T6；`docs/logo/logo.svg` L2 T5；`tests/backwards_compatibility/alltypes_legacy.c` L6、L40 T6；`tests/backwards_compatibility/alltypes_legacy.h` L8、L39、L54、L63、L158、L346 T6；`tests/fuzztest/corpus.zip` L5071、L5759、L15127、L17177 T6。若后续调整选取范围把这些文件纳入归档，需要重新登记并在节选中避开对应行。

## 取得方式与静态边界

取得方式为对 `https://github.com/nanopb/nanopb` 做浅克隆并核对标签 `nanopb-0.4.9.3` 的类型与提交，再以只读 Git 对象命令列出固定提交对象树、读取标签/提交/树元数据，并把选定路径的 blob 原始字节写入本目录。核对时 `git cat-file -t refs/tags/nanopb-0.4.9.3` 返回 `tag`，说明它是带独立对象的 annotated tag；标签者 `Petteri Aimonen <jpa@git.mail.kapsi.fi>`、时间戳 `1794397769 +0200`、消息 `v0.4.9.3`，标签对象中未见 PGP 签名段且签名未验证；解引用提交 `93550bb52a6216a7396d0a168a42b3a88223d811`，树 `863d3231db253cfd22bcb7f27d9be0a3c4cf5562`，父提交 `05a31ef6127fae6d52cd576a4397fc4c1e6e9319`，作者/提交者均为 `Petteri Aimonen <jpa@git.mail.kapsi.fi>`，时间戳 `1794397757 +0200`，主题 `Publishing nanopb-0.4.9.3`。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从对象库读取，避免工作区换行转换。

除浅克隆、只读 Git 对象访问、Python 文本统计与 SHA-256 计算外，本专题没有安装任何依赖、没有调用 protoc 或 nanopb 生成器、没有调用 CMake、Bazel、SCons 或 C 编译器、没有运行任何编码/解码、示例、测试或模糊测试程序、没有执行任何网络探测，也没有访问 GitHub 页面、issue/PR 链接或其它外部页面；所有结论来自固定提交的静态文本与逐文件哈希，未执行、未实测，也未与更早或更晚的标签做 diff。

## 完整文件清单

下面按六个分组列出全部 90 个归档文件的相对路径（相对 `nanopb-0.4.9.3/`）、字节数与行数；行数按 Python `splitlines()` 口径统计。90 个文件均为 LF 换行、无 CR；`examples/network_server/common.h`（175 字节、9 行）与 `tests/oneof/oneof.proto`（589 字节、32 行）两个文件原始字节没有末尾换行，归档保留原始字节，清单中的哈希也按原始无末尾换行的字节计算。

### 根目录、许可与构建元数据（19 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `AUTHORS.txt` | 6995 | 178 |
| `BUILD.bazel` | 4125 | 170 |
| `CHANGELOG.txt` | 31341 | 666 |
| `CMakeLists.txt` | 6917 | 187 |
| `CONTRIBUTING.md` | 1227 | 32 |
| `LICENSE.txt` | 898 | 20 |
| `MODULE.bazel` | 874 | 28 |
| `Package.swift` | 1471 | 64 |
| `README.md` | 4461 | 100 |
| `build.py` | 205 | 6 |
| `conanfile.py` | 968 | 33 |
| `library.json` | 1098 | 43 |
| `pb.h` | 45067 | 943 |
| `pb_common.c` | 12141 | 388 |
| `pb_common.h` | 1677 | 49 |
| `pb_decode.c` | 58279 | 1835 |
| `pb_decode.h` | 8092 | 216 |
| `pb_encode.c` | 30784 | 1010 |
| `pb_encode.h` | 7176 | 195 |

### 生成器与选项协议（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `generator/nanopb_generator` | 235 | 7 |
| `generator/nanopb_generator.bat` | 206 | 5 |
| `generator/nanopb_generator.py` | 118619 | 2835 |
| `generator/nanopb_generator.py2` | 460 | 13 |
| `generator/platformio_generator.py` | 6649 | 173 |
| `generator/proto/Makefile` | 126 | 10 |
| `generator/proto/__init__.py` | 4531 | 126 |
| `generator/proto/_utils.py` | 3338 | 110 |
| `generator/proto/google/protobuf/descriptor.proto` | 52085 | 1293 |
| `generator/proto/nanopb.proto` | 8421 | 213 |
| `generator/protoc` | 1801 | 49 |
| `generator/protoc-gen-nanopb` | 374 | 11 |
| `generator/protoc-gen-nanopb-py2` | 554 | 16 |
| `generator/protoc-gen-nanopb.bat` | 449 | 12 |
| `generator/protoc.bat` | 302 | 9 |

### 官方文档（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `docs/Makefile` | 825 | 23 |
| `docs/bazel_build.md` | 2488 | 86 |
| `docs/concepts.md` | 24653 | 635 |
| `docs/index.md` | 6361 | 158 |
| `docs/migration.md` | 31014 | 788 |
| `docs/reference.md` | 53035 | 1105 |
| `docs/security.md` | 4194 | 93 |
| `docs/whats_new.md` | 8209 | 173 |

### 示例程序（26 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `examples/cmake_relpath/CMakeLists.txt` | 383 | 13 |
| `examples/cmake_relpath/README.txt` | 533 | 18 |
| `examples/cmake_relpath/proto/simple.proto` | 226 | 11 |
| `examples/cmake_relpath/proto/sub/unlucky.proto` | 75 | 5 |
| `examples/cmake_relpath/simple.c` | 2323 | 73 |
| `examples/cmake_simple/CMakeLists.txt` | 338 | 12 |
| `examples/cmake_simple/README.txt` | 533 | 18 |
| `examples/cmake_simple/simple.c` | 2213 | 71 |
| `examples/cmake_simple/simple.proto` | 158 | 9 |
| `examples/network_server/Makefile` | 356 | 17 |
| `examples/network_server/README.txt` | 2135 | 60 |
| `examples/network_server/client.c` | 3880 | 138 |
| `examples/network_server/common.c` | 963 | 43 |
| `examples/network_server/common.h` | 175 | 9 |
| `examples/network_server/fileproto.options` | 632 | 16 |
| `examples/network_server/fileproto.proto` | 423 | 20 |
| `examples/network_server/server.c` | 4792 | 164 |
| `examples/simple/Makefile` | 722 | 22 |
| `examples/simple/README.txt` | 848 | 29 |
| `examples/simple/simple.c` | 2218 | 71 |
| `examples/simple/simple.proto` | 158 | 9 |
| `examples/using_union_messages/Makefile` | 412 | 20 |
| `examples/using_union_messages/README.txt` | 2039 | 55 |
| `examples/using_union_messages/decode.c` | 2620 | 95 |
| `examples/using_union_messages/encode.c` | 2321 | 90 |
| `examples/using_union_messages/unionproto.proto` | 631 | 32 |

### 构建辅助与平台适配（4 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `extra/FindNanopb.cmake` | 17792 | 456 |
| `extra/nanopb.mk` | 1091 | 40 |
| `extra/pb_syshdr.h` | 2451 | 120 |
| `extra/script_wrappers/nanopb_generator.py.in` | 1052 | 24 |

### 测试定义与测试源码（18 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `tests/Makefile` | 495 | 23 |
| `tests/SConstruct` | 9725 | 246 |
| `tests/alltypes/alltypes.options` | 242 | 8 |
| `tests/alltypes/alltypes.proto` | 5655 | 166 |
| `tests/alltypes/decode_alltypes.c` | 14445 | 329 |
| `tests/alltypes/encode_alltypes.c` | 6663 | 175 |
| `tests/basic_stream/decode_stream.c` | 2057 | 87 |
| `tests/callbacks/decode_callbacks.c` | 3101 | 97 |
| `tests/common_unittests/common_unittests.c` | 10871 | 151 |
| `tests/decode_unittests/decode_unittests.c` | 16429 | 446 |
| `tests/field_size_16/alltypes.options` | 183 | 7 |
| `tests/field_size_16/alltypes.proto` | 5022 | 156 |
| `tests/fixed_count/fixed_count.proto` | 996 | 38 |
| `tests/fixed_count/fixed_count_unittests.c` | 7406 | 236 |
| `tests/max_depth/max_depth.c` | 2592 | 71 |
| `tests/max_depth/max_depth.proto` | 508 | 43 |
| `tests/message_sizes/messages1.proto` | 548 | 29 |
| `tests/oneof/oneof.proto` | 589 | 32 |

<!-- kb-navigation:start -->

- [nanopb-0.4.9.3/](nanopb-0.4.9.3/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
