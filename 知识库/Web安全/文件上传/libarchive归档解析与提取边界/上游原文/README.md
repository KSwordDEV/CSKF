# 上游原文说明：libarchive v3.8.12

本目录是专题 [libarchive 归档解析与提取边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `libarchive/libarchive` 标签 `v3.8.12`（标签对象 `95776a77d85b34ee44024aae39ca4b3310e4a323`，解引用提交 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`）的 90 个选定文件，按仓库相对路径原样保存在 `libarchive-v3.8.12/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 libarchive、bsdtar 或 bsdunzip，未执行任何测试，未实测。

## 固定版本与许可

- 上游：<https://github.com/libarchive/libarchive>，标签 `v3.8.12`，标签对象 `95776a77d85b34ee44024aae39ca4b3310e4a323`，解引用提交 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`，提交日期 2026-12-21（提交时间 2026-12-21 23:49:01 +0100，提交作者 Martin Matuska <martin@matuska.de>，subject `Release 3.8.12`；标签对象日期 2026-12-22 00:26:51 +0100）。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "v3.8.12^{}"` 均返回该提交，`build/version` 内容为 `3008012`。
- 根目录许可：随附 `libarchive-v3.8.12/COPYING`（3,089 字节、65 行）。该文件说明 libarchive 发行版整体适用文件末尾的 BSD-2-Clause 式版权与免责声明，并列出例外：`libarchive/archive_read_support_filter_compress.c`、`libarchive/archive_write_add_filter_compress.c`、`libarchive/mtree.5` 另受 UC Regents 3-clause 条款约束；`libarchive/archive_parse_date.c` 为公有领域；`archive_blake2.h`、`archive_blake2_impl.h`、`archive_blake2s_ref.c`、`archive_blake2sp_ref.c` 为 CC0 1.0 Universal、OpenSSL、Apache 2.0 三选一；构建文件许可各异。上述例外文件未纳入本次 90 文件归档范围。
- 所选文件头部许可标注并不完全一致：静态扫描 90 个文件中有 12 个含 SPDX 标识，其中 10 个为 `BSD-2-Clause`，1 个为 `0BSD`（`libarchive/archive_read_support_format_7zip.c`），1 个为 `BSD-3-Clause`（`libarchive/archive_umask.c`）；其余文件按 `COPYING` 的说明以各文件开头声明与 `COPYING` 为准。此处只记录归档文本可观察到的标注，未作法律解释，也未对每个文件逐一判断条款适用性。
- 归档同时保留 `libarchive-v3.8.12/README.md`（项目定位、组件与支持格式说明）、`NEWS`（顶部为发布日期列表，最新两条为 3.8.12: Dec 22 2026 与 3.8.11: Oct 30 2026）、`SECURITY.md`（私有漏洞报告流程与 90 天披露窗口）以及手册页 `libarchive/libarchive.3`、`libarchive-formats.5`、`archive_write_disk.3`、`archive_read_extract.3`、`archive_write_set_options.3`、`tar/bsdtar.1`、`unzip/bsdunzip.1`。`NEWS` 只有发布日期条目；`libarchive_changes.3` 未选入，版本差异只能依据所归档文档与当前源码文本，并未检出旧版本历史。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游许可条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md)。

## 选取与排除

- 选取原则：围绕“读取入口与过滤器链 → 格式识别与条目解析 → 条目模型与硬链接解析 → 写入器分派与归档生成 → 磁盘写入与安全提取标志 → POSIX/Windows 路径清理与符号链接检查 → bsdtar/bsdunzip 命令行前端与路径改写”这条主线，选取直接参与这些机制的原始源码、公共与私有头文件、手册页、许可与项目文档，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个，按 8 个分组）：
  - 根文档与手册（9 个）：`COPYING`、`NEWS`、`README.md`、`SECURITY.md`、`libarchive/archive_read_extract.3`、`libarchive/archive_write_disk.3`、`libarchive/archive_write_set_options.3`、`libarchive/libarchive-formats.5`、`libarchive/libarchive.3`；
  - 公共 API、条目模型与选项（12 个）：`libarchive/archive.h`、`libarchive/archive_entry.c`、`libarchive/archive_entry.h`、`libarchive/archive_entry_link_resolver.c`、`libarchive/archive_entry_private.h`、`libarchive/archive_options.c`、`libarchive/archive_private.h`、`libarchive/archive_read_private.h`、`libarchive/archive_string.h`、`libarchive/archive_util.c`、`libarchive/archive_write_disk_private.h`、`libarchive/archive_write_private.h`；
  - 读取核心与分派（16 个）：`libarchive/archive_read.c`、`libarchive/archive_read_add_passphrase.c`、`libarchive/archive_read_append_filter.c`、`libarchive/archive_read_data_into_fd.c`、`libarchive/archive_read_extract.c`、`libarchive/archive_read_extract2.c`、`libarchive/archive_read_open_fd.c`、`libarchive/archive_read_open_file.c`、`libarchive/archive_read_open_filename.c`、`libarchive/archive_read_open_memory.c`、`libarchive/archive_read_set_format.c`、`libarchive/archive_read_set_options.c`、`libarchive/archive_read_support_filter_all.c`、`libarchive/archive_read_support_filter_by_code.c`、`libarchive/archive_read_support_format_all.c`、`libarchive/archive_read_support_format_by_code.c`；
  - 格式读取器（15 个）：`libarchive/archive_read_support_format_7zip.c`、`libarchive/archive_read_support_format_ar.c`、`libarchive/archive_read_support_format_cab.c`、`libarchive/archive_read_support_format_cpio.c`、`libarchive/archive_read_support_format_empty.c`、`libarchive/archive_read_support_format_iso9660.c`、`libarchive/archive_read_support_format_lha.c`、`libarchive/archive_read_support_format_mtree.c`、`libarchive/archive_read_support_format_rar.c`、`libarchive/archive_read_support_format_rar5.c`、`libarchive/archive_read_support_format_raw.c`、`libarchive/archive_read_support_format_tar.c`、`libarchive/archive_read_support_format_warc.c`、`libarchive/archive_read_support_format_xar.c`、`libarchive/archive_read_support_format_zip.c`；
  - 过滤器读取器（10 个）：`libarchive/archive_read_support_filter_bzip2.c`、`libarchive/archive_read_support_filter_gzip.c`、`libarchive/archive_read_support_filter_lz4.c`、`libarchive/archive_read_support_filter_lzop.c`、`libarchive/archive_read_support_filter_none.c`、`libarchive/archive_read_support_filter_program.c`、`libarchive/archive_read_support_filter_rpm.c`、`libarchive/archive_read_support_filter_uu.c`、`libarchive/archive_read_support_filter_xz.c`、`libarchive/archive_read_support_filter_zstd.c`；
  - 写入器与格式/过滤器分派（11 个）：`libarchive/archive_write.c`、`libarchive/archive_write_add_filter.c`、`libarchive/archive_write_add_filter_by_name.c`、`libarchive/archive_write_add_filter_gzip.c`、`libarchive/archive_write_open_filename.c`、`libarchive/archive_write_set_format.c`、`libarchive/archive_write_set_format_by_name.c`、`libarchive/archive_write_set_format_pax.c`、`libarchive/archive_write_set_format_ustar.c`、`libarchive/archive_write_set_format_zip.c`、`libarchive/archive_write_set_options.c`；
  - 磁盘写入与安全提取（6 个）：`libarchive/archive_match.c`、`libarchive/archive_pathmatch.c`、`libarchive/archive_umask.c`、`libarchive/archive_write_disk_posix.c`、`libarchive/archive_write_disk_set_standard_lookup.c`、`libarchive/archive_write_disk_windows.c`；
  - 命令行前端与路径处理（11 个）：`libarchive_fe/passphrase.c`、`tar/bsdtar.1`、`tar/bsdtar.c`、`tar/bsdtar.h`、`tar/cmdline.c`、`tar/creation_set.c`、`tar/read.c`、`tar/subst.c`、`tar/util.c`、`unzip/bsdunzip.1`、`unzip/bsdunzip.c`；
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md)）：`libarchive/` 中未选的过滤器实现（`compress`、`lzip`、`lzma`、`lrzip`、`grzip` 对应的支持/写过滤器文件）、compress 过滤器两文件与 `mtree.5` 例外文件，以及未选的其他源文件、`tar/` 下未选文件（如 `bsdtar.h` 之外的其他辅助实现、`creation_set.c` 之外的创建侧辅助文件、`util.c`/`read.c`/`subst.c`/`cmdline.c` 外的文件）、`unzip/` 下除 `bsdunzip.c` 与 `bsdunzip.1` 外未选文件、`libarchive_fe/` 与其他命令行工具（如 `bsdcpio`、`bsdcat`、`cpio`）、`examples/`、`contrib/`、测试与夹具、构建/打包/CI 配置、其他手册页与文档（均未逐文件枚举）；第三方压缩/加密库与外部命令行程序（zlib、bzip2、xz/lzma、zstd、lz4、lzop、lrzip、grzip，以及 gzip/bzip2 等外部可执行文件）未下载、未编译、未运行；真实归档样本、待提取目录与运行环境未纳入。
- 特别说明：所有归档文件均通过 `git show HEAD:<路径>` 从固定提交对象库直接读取原始 blob 字节，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CRLF，且均以 LF 结尾。

## 分组体量

共 8 个分组、90 个文件、2,474,246 字节、86,670 行；单文件最大为 `libarchive/archive_read_support_format_zip.c`（145,876 字节，4,927 行），行数最多为 `libarchive/archive_read_support_format_7zip.c`（5,197 行，134,190 字节），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根文档与手册 | 9 | 119,495 | 3,212 |
| 公共 API、条目模型与选项 | 12 | 226,677 | 6,911 |
| 读取核心与分派 | 16 | 133,911 | 4,598 |
| 格式读取器 | 15 | 1,160,291 | 41,710 |
| 过滤器读取器 | 10 | 129,453 | 4,926 |
| 写入器与格式/过滤器分派 | 11 | 230,645 | 7,744 |
| 磁盘写入与安全提取 | 6 | 285,836 | 10,497 |
| 命令行前端与路径处理 | 11 | 187,938 | 7,072 |
| 合计 | 90 | 2,474,246 | 86,670 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>libarchive-v3.8.12/<相对路径>`，按路径字典序排序；它列出 `libarchive-v3.8.12/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 10,816 字节，其 SHA-256 为 `9fbb6be534b8e0eccdfc75a5501d2ef5ef93c4332a9a3b0188c3fe00ce75e87a`（校验清单自身时请单独复算，不要把该值写入清单本身）。首行为 `30e556b3959e3985d66efefec5eaac51d4995053caa1d3cffe6eb916f146f229  libarchive-v3.8.12/COPYING`。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90/90 项一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 libarchive、bsdtar 或 bsdunzip。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本及临时克隆位于仓库外工作目录（`sub_libarchive/` 与会话工作区），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `libarchive-v3.8.12/<路径>`），字节与行数按归档文件实际内容统计（行数按换行符 `\n` 个数计，全部文件均以 LF 结尾）：

### 根文档与手册（9 个）

- `libarchive-v3.8.12/COPYING` — 3,089 字节 / 65 行
- `libarchive-v3.8.12/NEWS` — 33,707 字节 / 797 行
- `libarchive-v3.8.12/README.md` — 11,351 字节 / 250 行
- `libarchive-v3.8.12/SECURITY.md` — 1,153 字节 / 26 行
- `libarchive-v3.8.12/libarchive/archive_read_extract.3` — 4,474 字节 / 135 行
- `libarchive-v3.8.12/libarchive/archive_write_disk.3` — 12,094 字节 / 360 行
- `libarchive-v3.8.12/libarchive/archive_write_set_options.3` — 24,783 字节 / 779 行
- `libarchive-v3.8.12/libarchive/libarchive-formats.5` — 20,486 字节 / 503 行
- `libarchive-v3.8.12/libarchive/libarchive.3` — 8,358 字节 / 297 行

### 公共 API、条目模型与选项（12 个）

- `libarchive-v3.8.12/libarchive/archive.h` — 56,460 字节 / 1,275 行
- `libarchive-v3.8.12/libarchive/archive_entry.c` — 60,105 字节 / 2,351 行
- `libarchive-v3.8.12/libarchive/archive_entry.h` — 36,454 字节 / 783 行
- `libarchive-v3.8.12/libarchive/archive_entry_link_resolver.c` — 12,730 字节 / 473 行
- `libarchive-v3.8.12/libarchive/archive_entry_private.h` — 6,516 字节 / 210 行
- `libarchive-v3.8.12/libarchive/archive_options.c` — 5,346 字节 / 221 行
- `libarchive-v3.8.12/libarchive/archive_private.h` — 7,238 字节 / 214 行
- `libarchive-v3.8.12/libarchive/archive_read_private.h` — 9,326 字节 / 267 行
- `libarchive-v3.8.12/libarchive/archive_string.h` — 9,568 字节 / 244 行
- `libarchive-v3.8.12/libarchive/archive_util.c` — 15,266 字节 / 664 行
- `libarchive-v3.8.12/libarchive/archive_write_disk_private.h` — 1,798 字节 / 43 行
- `libarchive-v3.8.12/libarchive/archive_write_private.h` — 5,870 字节 / 166 行

### 读取核心与分派（16 个）

- `libarchive-v3.8.12/libarchive/archive_read.c` — 51,659 字节 / 1,903 行
- `libarchive-v3.8.12/libarchive/archive_read_add_passphrase.c` — 5,309 字节 / 189 行
- `libarchive-v3.8.12/libarchive/archive_read_append_filter.c` — 4,871 字节 / 161 行
- `libarchive-v3.8.12/libarchive/archive_read_data_into_fd.c` — 6,360 字节 / 229 行
- `libarchive-v3.8.12/libarchive/archive_read_extract.c` — 2,236 字节 / 59 行
- `libarchive-v3.8.12/libarchive/archive_read_extract2.c` — 4,550 字节 / 154 行
- `libarchive-v3.8.12/libarchive/archive_read_open_fd.c` — 6,716 字节 / 239 行
- `libarchive-v3.8.12/libarchive/archive_read_open_file.c` — 7,072 字节 / 260 行
- `libarchive-v3.8.12/libarchive/archive_read_open_filename.c` — 19,438 字节 / 651 行
- `libarchive-v3.8.12/libarchive/archive_read_open_memory.c` — 5,531 字节 / 188 行
- `libarchive-v3.8.12/libarchive/archive_read_set_format.c` — 3,390 字节 / 116 行
- `libarchive-v3.8.12/libarchive/archive_read_set_options.c` — 4,106 字节 / 132 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_all.c` — 3,548 字节 / 84 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_by_code.c` — 2,699 字节 / 69 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_all.c` — 3,524 字节 / 88 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_by_code.c` — 2,902 字节 / 76 行

### 格式读取器（15 个）

- `libarchive-v3.8.12/libarchive/archive_read_support_format_7zip.c` — 134,190 字节 / 5,197 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_ar.c` — 16,719 字节 / 612 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_cab.c` — 91,522 字节 / 3,460 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_cpio.c` — 36,419 字节 / 1,216 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_empty.c` — 2,937 字节 / 96 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_iso9660.c` — 102,673 字节 / 3,562 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_lha.c` — 89,038 字节 / 2,953 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_mtree.c` — 53,190 字节 / 2,130 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_rar.c` — 111,394 字节 / 3,949 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_rar5.c` — 133,097 字节 / 4,792 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_raw.c` — 5,714 字节 / 201 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_tar.c` — 121,144 字节 / 3,975 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_warc.c` — 22,673 字节 / 855 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_xar.c` — 93,705 字节 / 3,785 行
- `libarchive-v3.8.12/libarchive/archive_read_support_format_zip.c` — 145,876 字节 / 4,927 行

### 过滤器读取器（10 个）

- `libarchive-v3.8.12/libarchive/archive_read_support_filter_bzip2.c` — 9,521 字节 / 360 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_gzip.c` — 14,193 字节 / 564 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_lz4.c` — 21,938 字节 / 825 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_lzop.c` — 13,371 字节 / 493 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_none.c` — 1,896 字节 / 51 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_program.c` — 13,950 字节 / 527 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_rpm.c` — 6,076 字节 / 257 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_uu.c` — 18,554 字节 / 710 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_xz.c` — 20,918 字节 / 787 行
- `libarchive-v3.8.12/libarchive/archive_read_support_filter_zstd.c` — 9,036 字节 / 352 行

### 写入器与格式/过滤器分派（11 个）

- `libarchive-v3.8.12/libarchive/archive_write.c` — 24,434 字节 / 918 行
- `libarchive-v3.8.12/libarchive/archive_write_add_filter.c` — 2,735 字节 / 72 行
- `libarchive-v3.8.12/libarchive/archive_write_add_filter_by_name.c` — 2,693 字节 / 76 行
- `libarchive-v3.8.12/libarchive/archive_write_add_filter_gzip.c` — 13,200 字节 / 493 行
- `libarchive-v3.8.12/libarchive/archive_write_open_filename.c` — 7,102 字节 / 275 行
- `libarchive-v3.8.12/libarchive/archive_write_set_format.c` — 4,209 字节 / 124 行
- `libarchive-v3.8.12/libarchive/archive_write_set_format_by_name.c` — 3,507 字节 / 93 行
- `libarchive-v3.8.12/libarchive/archive_write_set_format_pax.c` — 67,964 字节 / 2,260 行
- `libarchive-v3.8.12/libarchive/archive_write_set_format_ustar.c` — 22,312 字节 / 748 行
- `libarchive-v3.8.12/libarchive/archive_write_set_format_zip.c` — 78,342 字节 / 2,556 行
- `libarchive-v3.8.12/libarchive/archive_write_set_options.c` — 4,147 字节 / 129 行

### 磁盘写入与安全提取（6 个）

- `libarchive-v3.8.12/libarchive/archive_match.c` — 47,929 字节 / 1,870 行
- `libarchive-v3.8.12/libarchive/archive_pathmatch.c` — 11,275 字节 / 480 行
- `libarchive-v3.8.12/libarchive/archive_umask.c` — 3,570 字节 / 101 行
- `libarchive-v3.8.12/libarchive/archive_write_disk_posix.c` — 132,239 字节 / 4,817 行
- `libarchive-v3.8.12/libarchive/archive_write_disk_set_standard_lookup.c` — 7,351 字节 / 269 行
- `libarchive-v3.8.12/libarchive/archive_write_disk_windows.c` — 83,472 字节 / 2,960 行

### 命令行前端与路径处理（11 个）

- `libarchive-v3.8.12/libarchive_fe/passphrase.c` — 9,754 字节 / 343 行
- `libarchive-v3.8.12/tar/bsdtar.1` — 42,560 字节 / 1,525 行
- `libarchive-v3.8.12/tar/bsdtar.c` — 33,323 字节 / 1,150 行
- `libarchive-v3.8.12/tar/bsdtar.h` — 7,391 字节 / 226 行
- `libarchive-v3.8.12/tar/cmdline.c` — 13,575 字节 / 411 行
- `libarchive-v3.8.12/tar/creation_set.c` — 5,772 字节 / 266 行
- `libarchive-v3.8.12/tar/read.c` — 10,829 字节 / 420 行
- `libarchive-v3.8.12/tar/subst.c` — 8,075 字节 / 363 行
- `libarchive-v3.8.12/tar/util.c` — 19,251 字节 / 733 行
- `libarchive-v3.8.12/unzip/bsdunzip.1` — 5,360 字节 / 202 行
- `libarchive-v3.8.12/unzip/bsdunzip.c` — 32,048 字节 / 1,433 行

<!-- kb-navigation:start -->

- [libarchive-v3.8.12/](libarchive-v3.8.12/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
