# 上游原文说明：libxml2 v2.15.4

本目录是专题 [libxml2 解析与实体边界](../README.md) 的上游原文归档。内容为 GNOME libxml2 仓库标签 `v2.15.4`（带注释标签对象 `9fac185ccc0b719eb647db902d5c13c3aaa96263`，解引用提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，提交日期 2026-09-01）的 90 个选定文件，按仓库相对路径原样保存在 `libxml2-v2.15.4/` 下，逐字节取自固定提交的 Git blob（`git cat-file blob 96498992efa48d52b0e8b83058bd88dbdaf153c1:<路径>`），未改动任何字符。仓库规范地址为 <https://github.com/GNOME/libxml2>，实际通过官方 GitLab 镜像 <https://gitlab.gnome.org/GNOME/libxml2> 浅克隆取得并核对固定标签。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 libxml2，未执行任何测试或解析流程，未实测。

## 固定版本与许可

- 上游：<https://github.com/GNOME/libxml2>，实际取得镜像 <https://gitlab.gnome.org/GNOME/libxml2>（归档 `README.md` 第 9 至 10 行也指向该 GitLab 仓库）。标签 `v2.15.4`，带注释标签对象 `9fac185ccc0b719eb647db902d5c13c3aaa96263`，解引用提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，提交日期 2026-09-01（`2026-09-01T18:16:32+02:00`，UTC 16:16:32Z），作者与提交者为 Daniel Garcia Moreno `<dani@danigm.net>`，提交主题 `Release v2.15.4`。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "v2.15.4^{}"` 均返回该提交，提交树为 `015caab0d02c2033cbf9e800efc2263e00acd1fd`，固定提交共有 3,890 个路径。
- 根目录许可：仓库根目录没有 `LICENSE` 或 `COPYING` 文件；归档随附 `libxml2-v2.15.4/Copyright`（1,314 字节、24 行，SHA-256 `5d4873884a890122a4b9b20ad56ac6f7da1d796a5bfcf04a427970ac96217626`），正文为 MIT 许可，含 `Copyright (C) 1998-2012 Daniel Veillard.  All Rights Reserved.` 与 `Copyright (C) The Libxml2 Contributors.`，首段注明 `dict.c` 与 `list.c` “covered by a similar licence but with different Copyright notices”。仓库根 `README.md` 第 20 行写明 “This code is released under the MIT License, see the Copyright file.”，第 27 至 29 行提示不推荐使用本软件处理不可信数据。归档的 90 个文件中未出现 `SPDX-License-Identifier` 标记，因此“SPDX: MIT”是依据 `Copyright` 正文与 `README.md` 的人工判定，不是上游源码提供的 SPDX 文件头；`dict.c`/`list.c` 的例外以 `Copyright` 原文为准。所选源文件、文档与元数据未改动任何字符。
- 归档同时保留 `libxml2-v2.15.4/README.md`（6,886 字节、200 行，项目定位、许可、安全提示与构建入口）、`Copyright`（24 行）、`VERSION`（7 字节、1 行，内容 `2.15.4`）、`NEWS`（248,796 字节、5,509 行，版本说明与变更条目）、`doc/mainpage.md`（632 字节、25 行）、`doc/xmllint.xml`（1,068 行）与 `doc/xmlcatalog.xml`（476 行），以及 `meson.build`、`meson_options.txt`、`CMakeLists.txt`、`configure.ac`、`config.h.cmake.in`、`include/libxml/xmlversion.h.in` 等构建元数据，用于核对项目定位、版本、选项、默认值与工具行为。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 MIT 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)。

## 选取与排除

- 选取原则：围绕“解析选项与上下文 → 主解析流程 → 实体声明/查找/展开与放大边界 → 外部资源加载、目录与 I/O → XInclude → DTD 与模式校验、Reader 与 `xmllint` → 错误通道、树与输出观测”这条主线，选取直接参与这些机制的原始源码、公共/私有头文件、构建与文档元数据，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录、许可、构建与文档（13 个）：`Copyright`、`README.md`、`VERSION`、`NEWS`、`doc/mainpage.md`、`doc/xmllint.xml`、`doc/xmlcatalog.xml`、`meson.build`、`meson_options.txt`、`CMakeLists.txt`、`configure.ac`、`config.h.cmake.in`、`include/libxml/xmlversion.h.in`
  - 公共 API 头文件（19 个）：`include/libxml/parser.h`、`include/libxml/parserInternals.h`、`include/libxml/tree.h`、`include/libxml/entities.h`、`include/libxml/valid.h`、`include/libxml/xmlIO.h`、`include/libxml/encoding.h`、`include/libxml/dict.h`、`include/libxml/hash.h`、`include/libxml/xmlstring.h`、`include/libxml/xmlmemory.h`、`include/libxml/chvalid.h`、`include/libxml/xmlerror.h`、`include/libxml/SAX.h`、`include/libxml/SAX2.h`、`include/libxml/catalog.h`、`include/libxml/uri.h`、`include/libxml/xinclude.h`、`include/libxml/xmlreader.h`
  - 私有实现头（10 个）：`include/private/parser.h`、`include/private/entities.h`、`include/private/tree.h`、`include/private/io.h`、`include/private/dict.h`、`include/private/buf.h`、`include/private/error.h`、`include/private/globals.h`、`include/private/cata.h`、`include/private/xinclude.h`
  - 解析核心、SAX、上下文与基础缓冲（12 个）：`parser.c`、`parserInternals.c`、`SAX2.c`、`globals.c`、`error.c`、`threads.c`、`buf.c`、`dict.c`、`hash.c`、`encoding.c`、`chvalid.c`、`libxml.h`
  - 实体、树模型、URI与输出调试（10 个）：`entities.c`、`tree.c`、`list.c`、`xmlstring.c`、`xmlmemory.c`、`uri.c`、`debugXML.c`、`xmlsave.c`、`include/libxml/debugXML.h`、`include/libxml/xmlsave.h`
  - I/O、目录、XInclude 与流式读取（7 个）：`xmlIO.c`、`nanohttp.c`、`include/libxml/nanohttp.h`、`include/libxml/nanoftp.h`、`catalog.c`、`xinclude.c`、`xmlreader.c`
  - DTD、RELAX NG、Schematron、XML Schema 与正则（15 个）：`valid.c`、`include/libxml/relaxng.h`、`relaxng.c`、`include/libxml/schematron.h`、`schematron.c`、`include/libxml/xmlschemas.h`、`include/libxml/schemasInternals.h`、`xmlschemas.c`、`include/libxml/xmlschemastypes.h`、`xmlschemastypes.c`、`include/libxml/xmlregexp.h`、`xmlregexp.c`、`include/libxml/pattern.h`、`pattern.c`、`include/private/regexp.h`
  - CLI 与目录工具（4 个）：`xmllint.c`、`shell.c`、`xmlcatalog.c`、`lintmain.c`
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)）：固定提交共 3,890 个路径，除上述 90 个文件外的其余路径未归档，包括测试套件、测试夹具与模糊测试语料（未逐一枚举）、其余文档与前端资源、`examples/` 等示例、语言绑定与生成代码、未选构建/CI 配置与其他目录脚本（`test/`、`fuzz/`、`examples/`、`python/`、`doc/` 中未选部分等，均未逐文件枚举）。测试、夹具与生成物未复制；未安装、未编译或运行任何测试。
- 第三方依赖（如 zlib、liblzma、libiconv/ICU、readline 等构建选项所涉外部库）未下载、未安装、未编译、未读取源码；归档 `nanohttp.c` 在 2.15 已是 HTTP ABI 兼容桩，内置 HTTP 客户端已移除，本专题也未访问网络端点、XML 目录服务、真实目标或隔离验证服务。
- 检测规则与查询语言（如 Sigma、YARA、Suricata 规则或 SIEM 查询）不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件，仅在 [检测映射.md](../检测映射.md) 第 6 节提供“查询与验证方向草稿”，明确不是可部署规则且未执行验证。
- 特别说明：所有归档文件均通过 `git cat-file blob 96498992efa48d52b0e8b83058bd88dbdaf153c1:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与清单及源克隆对象比对一致；90 个文件全部为 LF 换行、无 CR、且均以 LF 结尾。归档统计行数按归档字节中的换行符计数（全部文件以 LF 结尾，与物理行数一致）。

## 分组体量

共 8 个分组、90 个文件、4,465,013 字节、154,069 行；单文件最大为 `xmlschemas.c`（820,720 字节，28,492 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可、构建与文档 | 13 | 397,885 | 10,299 |
| 公共 API 头文件 | 19 | 243,156 | 8,680 |
| 私有实现头 | 10 | 14,553 | 503 |
| 解析核心、SAX、上下文与基础缓冲 | 12 | 834,385 | 30,178 |
| 实体、树模型、URI与输出调试 | 10 | 509,170 | 19,269 |
| I/O、目录、XInclude 与流式读取 | 7 | 402,214 | 14,846 |
| DTD、RELAX NG、Schematron、XML Schema 与正则 | 15 | 1,890,992 | 64,570 |
| CLI 与目录工具 | 4 | 172,658 | 5,724 |
| 合计 | 90 | 4,465,013 | 154,069 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>libxml2-v2.15.4/<相对路径>`，按路径字典序排序；它列出 `libxml2-v2.15.4/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。首行为 `7eaa7ede8fcb65853850004253d1e2d298d4d1f80816e74b3b437a5b2ceedf7f  libxml2-v2.15.4/CMakeLists.txt`，末行为 `ce4ad70f28c61c61dc64a513ff909e2d614368f552dc285f256a3fc05d5be135  libxml2-v2.15.4/xmlstring.c`。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 8,973 字节，其 SHA-256 为 `c47419e45823c349acbb45e7afab972cf79b80d6d2b902b9dba171c19301017d`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 libxml2。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；取得克隆与构建/自检脚本位于仓库外会话工作目录（`sub_libxml2/` 为取得克隆，构建与自检脚本位于其上层的 workspace），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `libxml2-v2.15.4/<路径>`），字节与行数按归档文件实际内容统计：

### 根目录、许可、构建与文档（13 个）

- `libxml2-v2.15.4/Copyright` — 1,314 字节 / 24 行
- `libxml2-v2.15.4/README.md` — 6,886 字节 / 200 行
- `libxml2-v2.15.4/VERSION` — 7 字节 / 1 行
- `libxml2-v2.15.4/NEWS` — 248,796 字节 / 5,509 行
- `libxml2-v2.15.4/doc/mainpage.md` — 632 字节 / 25 行
- `libxml2-v2.15.4/doc/xmllint.xml` — 38,823 字节 / 1,068 行
- `libxml2-v2.15.4/doc/xmlcatalog.xml` — 18,766 字节 / 476 行
- `libxml2-v2.15.4/meson.build` — 17,230 字节 / 664 行
- `libxml2-v2.15.4/meson_options.txt` — 2,749 字节 / 170 行
- `libxml2-v2.15.4/CMakeLists.txt` — 28,285 字节 / 842 行
- `libxml2-v2.15.4/configure.ac` — 28,990 字节 / 1,030 行
- `libxml2-v2.15.4/config.h.cmake.in` — 994 字节 / 35 行
- `libxml2-v2.15.4/include/libxml/xmlversion.h.in` — 4,413 字节 / 255 行

### 公共 API 头文件（19 个）

- `libxml2-v2.15.4/include/libxml/parser.h` — 60,306 字节 / 2,161 行
- `libxml2-v2.15.4/include/libxml/parserInternals.h` — 13,849 字节 / 544 行
- `libxml2-v2.15.4/include/libxml/tree.h` — 40,243 字节 / 1,576 行
- `libxml2-v2.15.4/include/libxml/entities.h` — 4,379 字节 / 167 行
- `libxml2-v2.15.4/include/libxml/valid.h` — 11,888 字节 / 452 行
- `libxml2-v2.15.4/include/libxml/xmlIO.h` — 11,594 字节 / 401 行
- `libxml2-v2.15.4/include/libxml/encoding.h` — 9,863 字节 / 340 行
- `libxml2-v2.15.4/include/libxml/dict.h` — 1,780 字节 / 85 行
- `libxml2-v2.15.4/include/libxml/hash.h` — 6,962 字节 / 248 行
- `libxml2-v2.15.4/include/libxml/xmlstring.h` — 5,248 字节 / 139 行
- `libxml2-v2.15.4/include/libxml/xmlmemory.h` — 5,050 字节 / 203 行
- `libxml2-v2.15.4/include/libxml/chvalid.h` — 4,821 字节 / 218 行
- `libxml2-v2.15.4/include/libxml/xmlerror.h` — 39,335 字节 / 1,065 行
- `libxml2-v2.15.4/include/libxml/SAX.h` — 395 字节 / 21 行
- `libxml2-v2.15.4/include/libxml/SAX2.h` — 4,235 字节 / 173 行
- `libxml2-v2.15.4/include/libxml/catalog.h` — 5,075 字节 / 210 行
- `libxml2-v2.15.4/include/libxml/uri.h` — 2,727 字节 / 105 行
- `libxml2-v2.15.4/include/libxml/xinclude.h` — 2,875 字节 / 122 行
- `libxml2-v2.15.4/include/libxml/xmlreader.h` — 12,531 字节 / 450 行

### 私有实现头（10 个）

- `libxml2-v2.15.4/include/private/parser.h` — 6,163 字节 / 190 行
- `libxml2-v2.15.4/include/private/entities.h` — 639 字节 / 24 行
- `libxml2-v2.15.4/include/private/tree.h` — 842 字节 / 26 行
- `libxml2-v2.15.4/include/private/io.h` — 1,747 字节 / 61 行
- `libxml2-v2.15.4/include/private/dict.h` — 1,783 字节 / 74 行
- `libxml2-v2.15.4/include/private/buf.h` — 1,008 字节 / 45 行
- `libxml2-v2.15.4/include/private/error.h` — 1,602 字节 / 46 行
- `libxml2-v2.15.4/include/private/globals.h` — 302 字节 / 15 行
- `libxml2-v2.15.4/include/private/cata.h` — 257 字节 / 13 行
- `libxml2-v2.15.4/include/private/xinclude.h` — 210 字节 / 9 行

### 解析核心、SAX、上下文与基础缓冲（12 个）

- `libxml2-v2.15.4/parser.c` — 390,807 字节 / 13,757 行
- `libxml2-v2.15.4/parserInternals.c` — 100,636 字节 / 3,741 行
- `libxml2-v2.15.4/SAX2.c` — 80,213 字节 / 2,842 行
- `libxml2-v2.15.4/globals.c` — 29,484 字节 / 1,159 行
- `libxml2-v2.15.4/error.c` — 41,379 字节 / 1,379 行
- `libxml2-v2.15.4/threads.c` — 11,648 字节 / 518 行
- `libxml2-v2.15.4/buf.c` — 26,169 字节 / 1,164 行
- `libxml2-v2.15.4/dict.c` — 25,613 字节 / 1,037 行
- `libxml2-v2.15.4/hash.c` — 35,283 字节 / 1,297 行
- `libxml2-v2.15.4/encoding.c` — 86,982 字节 / 3,003 行
- `libxml2-v2.15.4/chvalid.c` — 3,469 字节 / 174 行
- `libxml2-v2.15.4/libxml.h` — 2,702 字节 / 107 行

### 实体、树模型、URI与输出调试（10 个）

- `libxml2-v2.15.4/entities.c` — 19,948 字节 / 728 行
- `libxml2-v2.15.4/tree.c` — 231,109 字节 / 8,908 行
- `libxml2-v2.15.4/list.c` — 15,193 字节 / 710 行
- `libxml2-v2.15.4/xmlstring.c` — 30,425 字节 / 1,144 行
- `libxml2-v2.15.4/xmlmemory.c` — 13,601 字节 / 554 行
- `libxml2-v2.15.4/uri.c` — 71,482 字节 / 2,783 行
- `libxml2-v2.15.4/debugXML.c` — 44,044 字节 / 1,523 行
- `libxml2-v2.15.4/xmlsave.c` — 78,237 字节 / 2,681 行
- `libxml2-v2.15.4/include/libxml/debugXML.h` — 1,655 字节 / 82 行
- `libxml2-v2.15.4/include/libxml/xmlsave.h` — 3,476 字节 / 156 行

### I/O、目录、XInclude 与流式读取（7 个）

- `libxml2-v2.15.4/xmlIO.c` — 72,748 字节 / 2,923 行
- `libxml2-v2.15.4/nanohttp.c` — 7,008 字节 / 307 行
- `libxml2-v2.15.4/include/libxml/nanohttp.h` — 2,144 字节 / 101 行
- `libxml2-v2.15.4/include/libxml/nanoftp.h` — 323 字节 / 19 行
- `libxml2-v2.15.4/catalog.c` — 102,133 字节 / 3,899 行
- `libxml2-v2.15.4/xinclude.c` — 61,155 字节 / 2,193 行
- `libxml2-v2.15.4/xmlreader.c` — 156,703 字节 / 5,404 行

### DTD、RELAX NG、Schematron、XML Schema 与正则（15 个）

- `libxml2-v2.15.4/valid.c` — 180,445 字节 / 6,575 行
- `libxml2-v2.15.4/include/libxml/relaxng.h` — 6,150 字节 / 229 行
- `libxml2-v2.15.4/relaxng.c` — 359,511 字节 / 10,751 行
- `libxml2-v2.15.4/include/libxml/schematron.h` — 4,259 字节 / 151 行
- `libxml2-v2.15.4/schematron.c` — 61,914 字节 / 2,013 行
- `libxml2-v2.15.4/include/libxml/xmlschemas.h` — 6,930 字节 / 248 行
- `libxml2-v2.15.4/include/libxml/schemasInternals.h` — 23,260 字节 / 805 行
- `libxml2-v2.15.4/xmlschemas.c` — 820,720 字节 / 28,492 行
- `libxml2-v2.15.4/include/libxml/xmlschemastypes.h` — 4,542 字节 / 158 行
- `libxml2-v2.15.4/xmlschemastypes.c` — 182,824 字节 / 6,148 行
- `libxml2-v2.15.4/include/libxml/xmlregexp.h` — 2,453 字节 / 113 行
- `libxml2-v2.15.4/xmlregexp.c` — 176,369 字节 / 6,398 行
- `libxml2-v2.15.4/include/libxml/pattern.h` — 2,603 字节 / 104 行
- `libxml2-v2.15.4/pattern.c` — 58,369 字节 / 2,359 行
- `libxml2-v2.15.4/include/private/regexp.h` — 643 字节 / 26 行

### CLI 与目录工具（4 个）

- `libxml2-v2.15.4/xmllint.c` — 105,096 字节 / 3,422 行
- `libxml2-v2.15.4/shell.c` — 50,515 字节 / 1,598 行
- `libxml2-v2.15.4/xmlcatalog.c` — 16,796 字节 / 690 行
- `libxml2-v2.15.4/lintmain.c` — 251 字节 / 14 行

<!-- kb-navigation:start -->

- [libxml2-v2.15.4/](libxml2-v2.15.4/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
