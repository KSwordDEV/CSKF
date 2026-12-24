# 拆解注释目录说明

本目录是“libarchive 归档解析与提取边界”专题的逐段中文注释，共 5 篇。每篇都绑定 `上游原文/` 下固定提交文件的实际行号：每个小节先给出单独一行的 `原文件 <路径> L起-止：` 标注（路径以反引号包裹），下一行紧跟代码围栏中的对应固定提交原文（由构建脚本按节选标记从归档原文逐行抽取），随后以中文段落解释该段源码的用途、默认值、分支、调用关系与可见边界。所有代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符（仅去除行尾回车符）；上游原文与中文补写分文件保存。全部内容为静态阅读，未安装、未编译、未启动或执行 libarchive、bsdtar、bsdunzip，未运行任何解包、压缩、口令读取或测试流程，结论未执行、未实测。

## 篇目与对应上游

固定上游：<https://github.com/libarchive/libarchive>，标签 `v3.8.12`（标签对象 `95776a77d85b34ee44024aae39ca4b3310e4a323`），解引用提交 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`，提交日期 2026-12-21，根目录 `COPYING` 主体为 BSD-2-Clause（含若干例外条目，详见 [上游原文/README.md](../上游原文/README.md)）。下表“覆盖文件与行号范围”均相对 `上游原文/libarchive-v3.8.12/`，行号为该固定提交文件的行号。

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围（相对 `上游原文/libarchive-v3.8.12/`） |
| --- | ---: | ---: | --- |
| [01-读取入口与过滤器链注释.md](01-读取入口与过滤器链注释.md) | 26 | 13 | libarchive/archive_private.h:58-174<br>libarchive/archive_read_private.h:43-116<br>libarchive/archive_read_private.h:148-230<br>libarchive/archive_read.c:96-117<br>libarchive/archive_read.c:1271-1314<br>libarchive/archive_read.c:1321-1353<br>libarchive/archive_read_open_filename.c:107-163<br>libarchive/archive_read_open_filename.c:257-301<br>libarchive/archive_read_open_memory.c:56-92<br>libarchive/archive_read_open_memory.c:113-176<br>libarchive/archive_read.c:454-576<br>libarchive/archive_read.c:585-640<br>libarchive/archive_read.c:769-816<br>libarchive/archive_read.c:653-737<br>libarchive/archive_read.c:895-974<br>libarchive/archive_read.c:994-1024<br>libarchive/archive_read_set_format.c:36-115<br>libarchive/archive_read_set_options.c:73-132<br>libarchive/archive_read_support_format_all.c:50-88<br>libarchive/archive_read_support_filter_all.c:40-84<br>libarchive/archive_read_support_filter_none.c:40-51<br>libarchive/archive_read_support_filter_program.c:200-229<br>libarchive/archive_read_support_filter_program.c:239-298<br>libarchive/archive_read_support_filter_program.c:399-448<br>libarchive/archive_read_support_filter_gzip.c:236-271<br>libarchive/archive_read_data_into_fd.c:113-212 |
| [02-归档格式解析与条目构建注释.md](02-归档格式解析与条目构建注释.md) | 26 | 9 | libarchive/archive_entry_private.h:80-208<br>libarchive/archive_entry.c:144-162<br>libarchive/archive_entry.c:249-265<br>libarchive/archive_entry_link_resolver.c:174-273<br>libarchive/archive_read_support_format_by_code.c:36-76<br>libarchive/archive_read_support_format_tar.c:374-438<br>libarchive/archive_read_support_format_tar.c:745-772<br>libarchive/archive_read_support_format_tar.c:779-830<br>libarchive/archive_read_support_format_tar.c:1027-1081<br>libarchive/archive_read_support_format_tar.c:1375-1468<br>libarchive/archive_read_support_format_tar.c:2013-2078<br>libarchive/archive_read_support_format_tar.c:2535-2656<br>libarchive/archive_read_support_format_tar.c:3195-3302<br>libarchive/archive_read_support_format_tar.c:3436-3471<br>libarchive/archive_read_support_format_zip.c:3815-3859<br>libarchive/archive_read_support_format_zip.c:3862-3870<br>libarchive/archive_read_support_format_zip.c:3888-3913<br>libarchive/archive_read_support_format_zip.c:1247-1362<br>libarchive/archive_read_support_format_zip.c:1389-1430<br>libarchive/archive_read_support_format_zip.c:1526-1638<br>libarchive/archive_read_support_format_zip.c:4061-4102<br>libarchive/archive_read_support_format_7zip.c:615-628<br>libarchive/archive_read_support_format_7zip.c:930-1049<br>libarchive/archive_read_support_format_rar5.c:4752-4792<br>libarchive/archive_read_support_format_iso9660.c:497-564<br>libarchive/archive_read_support_format_iso9660.c:2667-2743 |
| [03-写入器分派、条目模型与归档生成注释.md](03-写入器分派、条目模型与归档生成注释.md) | 27 | 13 | libarchive/archive_write_private.h:46-63<br>libarchive/archive_write_private.h:75-133<br>libarchive/archive_write.c:110-126<br>libarchive/archive_write.c:132-144<br>libarchive/archive_write.c:586-626<br>libarchive/archive_write.c:778-840<br>libarchive/archive_write.c:842-881<br>libarchive/archive_write.c:883-897<br>libarchive/archive_write_set_format.c:40-80<br>libarchive/archive_write_set_format.c:82-124<br>libarchive/archive_write_set_format_by_name.c:42-93<br>libarchive/archive_write_add_filter.c:39-72<br>libarchive/archive_write_add_filter_by_name.c:43-76<br>libarchive/archive_write_set_options.c:65-129<br>libarchive/archive_options.c:25-98<br>libarchive/archive_options.c:100-168<br>libarchive/archive_options.c:170-221<br>libarchive/archive_write_open_filename.c:69-132<br>libarchive/archive_write_set_format_pax.c:114-169<br>libarchive/archive_write_set_format_pax.c:171-233<br>libarchive/archive_write_set_format_pax.c:680-790<br>libarchive/archive_write_set_format_ustar.c:162-202<br>libarchive/archive_write_set_format_ustar.c:233-351<br>libarchive/archive_write_set_format_zip.c:707-760<br>libarchive/archive_write_set_format_zip.c:774-920<br>libarchive/archive_write_add_filter_gzip.c:90-143<br>libarchive/archive_write_add_filter_gzip.c:157-215 |
| [04-磁盘提取与安全标志注释.md](04-磁盘提取与安全标志注释.md) | 28 | 8 | libarchive/archive.h:708-752<br>libarchive/archive_write_disk.3:50-200<br>libarchive/archive_write_disk.3:292-360<br>libarchive/archive_read_extract.c:37-59<br>libarchive/archive_read_extract2.c:80-110<br>libarchive/archive_read_extract2.c:124-154<br>libarchive/archive_write_disk_posix.c:584-653<br>libarchive/archive_write_disk_posix.c:2118-2281<br>libarchive/archive_write_disk_posix.c:2285-2300<br>libarchive/archive_write_disk_posix.c:2307-2331<br>libarchive/archive_write_disk_posix.c:2336-2408<br>libarchive/archive_write_disk_posix.c:2411-2425<br>libarchive/archive_write_disk_posix.c:2850-2903<br>libarchive/archive_write_disk_posix.c:2951-3032<br>libarchive/archive_write_disk_posix.c:3036-3154<br>libarchive/archive_write_disk_posix.c:3165-3180<br>libarchive/archive_write_disk_posix.c:3256-3351<br>libarchive/archive_write_disk_posix.c:3354-3368<br>libarchive/archive_write_disk_posix.c:419-442<br>libarchive/archive_write_disk_posix.c:2067-2104<br>libarchive/archive_write_disk_set_standard_lookup.c:85-158<br>libarchive/archive_umask.c:48-101<br>libarchive/archive_write_disk_windows.c:782-790<br>libarchive/archive_write_disk_windows.c:803-867<br>libarchive/archive_write_disk_windows.c:1448-1630<br>libarchive/archive_write_disk_windows.c:1657-1882<br>libarchive/archive_write_disk_windows.c:2132-2284<br>libarchive/archive_write_disk_windows.c:2310-2492 |
| [05-命令行前端与路径清理边界注释.md](05-命令行前端与路径清理边界注释.md) | 25 | 9 | tar/bsdtar.c:111-114<br>tar/bsdtar.c:233-252<br>tar/bsdtar.c:475-510<br>tar/bsdtar.c:716-726<br>tar/bsdtar.c:743-770<br>tar/bsdtar.c:783-786<br>tar/bsdtar.c:945-964<br>tar/util.c:292-328<br>tar/util.c:357-405<br>tar/util.c:420-525<br>tar/read.c:83-99<br>tar/read.c:166-209<br>tar/read.c:247-302<br>tar/read.c:340-362<br>tar/read.c:365-386<br>tar/bsdtar.1:833-867<br>tar/bsdtar.1:993-1005<br>tar/bsdtar.1:1309-1361<br>unzip/bsdunzip.c:374-393<br>unzip/bsdunzip.c:786-813<br>unzip/bsdunzip.c:831-905<br>libarchive/archive_match.c:285-320<br>libarchive/archive_pathmatch.c:393-435<br>tar/subst.c:226-282<br>libarchive_fe/passphrase.c:327-342 |
| 合计 | 132 | 52 | — |

上表由构建脚本根据五篇注释的节选标记自动生成，节选数与每处 `路径:起-止` 行号范围均与正文一致；各篇开头声明的节选数与表中数字相同。五篇去重后共覆盖 52 个上游文件。

## 与主文的对应关系

| 注释篇目 | 主题 | 对应主文章节 |
| --- | --- | --- |
| [01-读取入口与过滤器链注释.md](01-读取入口与过滤器链注释.md) | `struct archive` 状态机、读对象与 16 槽位注册表、`archive_read_open1`/`choose_filters`/`choose_format`、`next_header2`/`archive_read_data`/`archive_read_data_skip`、读侧选项分派、格式/过滤器全量注册、`+program` 外部程序过滤器、gzip 竞标与无 zlib 回退、`archive_read_data_into_fd` 声明长度截断 | [机制与源码拆解.md](../机制与源码拆解.md) 第 3、4、13 章 |
| [02-归档格式解析与条目构建注释.md](02-归档格式解析与条目构建注释.md) | `struct archive_entry` 与位图、条目清理/创建、`archive_entry_linkify` 四种硬链接策略、格式编码分派、tar 竞标/校验和/PAX/GNU sparse、zip 选项/双注册/本地头/路径/符号链接、7zip 竞标与读头、rar5 注册、iso9660 竞标与 Rock Ridge `SL` | [机制与源码拆解.md](../机制与源码拆解.md) 第 5、6 章 |
| [03-写入器分派、条目模型与归档生成注释.md](03-写入器分派、条目模型与归档生成注释.md) | 写入过滤器链与写对象生命周期、`_archive_write_header`/finish/data、格式与过滤器编码及名称分派、`_archive_set_option`/`parse_option`、`archive_write_open_filename`、pax/ustar/zip 写头与 gzip 写过滤器 | [机制与源码拆解.md](../机制与源码拆解.md) 第 6、7 章 |
| [04-磁盘提取与安全标志注释.md](04-磁盘提取与安全标志注释.md) | `ARCHIVE_EXTRACT_*` 标志与手册契约、`archive_read_extract`/`archive_read_extract2`/`copy_data`、`_archive_write_disk_header`、`restore_entry`、硬链接与符号链接创建、`cleanup_pathname_fsobj`、`check_symlinks_fsobj`、`la_mktemp`、`edit_deep_directories`、uid/gid 查询、umask、Windows 重解析点识别/`check_symlinks_by_path`/宽字符路径清理 | [机制与源码拆解.md](../机制与源码拆解.md) 第 8、9、10、13 章 |
| [05-命令行前端与路径清理边界注释.md](05-命令行前端与路径清理边界注释.md) | `SECURITY` 宏与 `bsdtar` 默认提取标志、`-k`/`-P`/`-p`/`-U`/`--strip-components`/`--safe-writes`、`strip_components` 与 `strip_absolute_path`、`edit_pathname`、`tar_mode_x` 与 `read_archive` 主循环、`bsdtar(1)` 的 `-P`/`-p`/`-U`/SECURITY 节、`bsdunzip` 的 `make_dir`/`pathname_is_insecure`/`extract`、`archive_match_excluded`/`__archive_pathmatch`、`apply_substitution` 起始逻辑、`lafe_readpassphrase` | [机制与源码拆解.md](../机制与源码拆解.md) 第 11、12、13 章 |

## 使用说明

- 先读 [机制与源码拆解.md](../机制与源码拆解.md) 了解整体架构，再按主题选读本目录篇目；观测面、字段与检测方向见 [检测映射.md](../检测映射.md)，上游清单与校验见 [上游原文/README.md](../上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 行号对应固定提交 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`，不复用上游默认分支；需要核对原文时打开 `上游原文/libarchive-v3.8.12/<路径>` 按行号对照；原文与中文补写分文件保存，补写未改动上游字符。
- 每处的格式统一为：单独一行 `原文件 <被反引号包裹的路径> L起-止：`，下一行紧跟代码围栏，围栏内为归档原文对应闭区间的逐行内容，围栏之后是该处中文注释。节选均避开了归档文件中可能含禁用字面量的行。
- 每篇末尾都有“静态观察与未执行声明”，总结该篇读到的语义边界；注释中凡标明“静态观察”“静态推断”“未执行”“未实测”的结论均未在运行环境复现。
- 本目录全部篇目的“未安装、未编译、未运行”声明一致：其中的格式识别、解压、写入、磁盘提取、路径清理与命令行前端行为均来自固定提交源码与手册的文本阅读，不作实测结论。

## 复验方法

1. 校验原文完整性：进入 `上游原文/` 目录，使用 `sha256sum -c SHA256SUMS.txt`，或用 Python `hashlib.sha256` 逐行读取 `SHA256SUMS.txt` 并对其余列路径计算比对；应得到 90 个文件全部一致、无缺失或多余。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与其自身；其自身为 UTF-8 无 BOM、LF 换行，共 90 行、10,816 字节，SHA-256 为 `9fbb6be534b8e0eccdfc75a5501d2ef5ef93c4332a9a3b0188c3fe00ce75e87a`。
2. 校验提交一致：在取得克隆目录执行 `git -C <克隆目录> rev-parse HEAD`，应为 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`；`git -C <克隆目录> rev-parse "v3.8.12^{}"` 应为同一提交。归档文件来自该提交的 Git blob，而非工作区副本。
3. 校验节选与行号：按每篇每处的 `原文件 <路径> L起-止：` 标记打开 `上游原文/libarchive-v3.8.12/<路径>`，核对代码块与原文第起行至止行逐行一致；代码块由构建脚本抽取生成，不手工改写；若行号或内容不符，以归档原文与 `SHA256SUMS.txt` 为准并记录差异。
4. 校验篇目与节选数：五篇注释的节选数应为 26、26、27、28、25，合计 132 处（各篇均在 15～28 处范围）；覆盖文件数 13、9、13、8、9，去重后共 52 个文件；主文二级章节应为 15 章（见 [机制与源码拆解.md](../机制与源码拆解.md)）。
5. 链接与格式复验：剥离代码块后检查本目录与专题其它文档的相对链接是否指向仓库内实际存在且未被忽略的文件；本目录 README 的相邻链接（`../机制与源码拆解.md`、`../检测映射.md`、`../上游原文/README.md`、`../上游原文/SHA256SUMS.txt` 等）均应可解析。检查文件为 UTF-8 无 BOM、LF 换行，且禁用字面量为 0。
6. 本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 libarchive、bsdtar 或 bsdunzip 及其依赖；未复制来源、许可与静态缺口见[来源说明](../../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md)。

<!-- kb-navigation:start -->

- [01-读取入口与过滤器链注释.md](01-读取入口与过滤器链注释.md)
- [02-归档格式解析与条目构建注释.md](02-归档格式解析与条目构建注释.md)
- [03-写入器分派、条目模型与归档生成注释.md](03-写入器分派、条目模型与归档生成注释.md)
- [04-磁盘提取与安全标志注释.md](04-磁盘提取与安全标志注释.md)
- [05-命令行前端与路径清理边界注释.md](05-命令行前端与路径清理边界注释.md)

<!-- kb-navigation:end -->
