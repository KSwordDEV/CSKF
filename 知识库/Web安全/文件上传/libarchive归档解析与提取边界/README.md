# libarchive 归档解析与提取边界

本专题以开源 C 库 libarchive 及其命令行前端 `bsdtar`、`bsdunzip` 为样本，拆解归档解析与磁盘提取的机制边界：读取对象与过滤器链、格式竞标与条目模型、tar/zip/7zip/rar5/iso9660 等读取细节、写入器与格式/过滤器分派、选项解析、`ARCHIVE_EXTRACT_*` 标志、POSIX 与 Windows 路径清理、符号链接与硬链接检查、`bsdtar`/`bsdunzip` 前端的默认策略与路径改写、声明长度截断、失败路径与常见误解，以及对上传、备份与解包链路的影响和防护建议。重点不在“如何用 libarchive 打包或解压”，而在“一条提取路径在哪些条件下会越过目标目录、覆盖已有对象、穿过既有符号链接或执行外部程序，默认标志和前端策略各自承担了什么”。

上游固定为 GitHub 仓库 `libarchive/libarchive` 的标签 `v3.8.12`：标签对象为 `95776a77d85b34ee44024aae39ca4b3310e4a323`，解引用提交为 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`，提交日期 2026-12-21（提交作者 Martin Matuska `<martin@matuska.de>`，subject `Release 3.8.12`；标签对象日期 2026-12-22），`build/version` 内容为 `3008012`。本专题归档 90 个选定上游文件，共 2,474,246 字节、86,670 行，单文件最大为 `libarchive/archive_read_support_format_zip.c`（145,876 字节、4,927 行），行数最多为 `libarchive/archive_read_support_format_7zip.c`（5,197 行、134,190 字节），全部小于 5 MB。根目录 `COPYING` 为 BSD-2-Clause 式主许可并列出若干例外（例外文件未纳入 90 文件）；逐文件哈希见[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（90 行、10,816 字节，SHA-256 为 `9fbb6be534b8e0eccdfc75a5501d2ef5ef93c4332a9a3b0188c3fe00ce75e87a`），清单说明与完整列表见[上游原文/README.md](上游原文/README.md)。

内容全部来自固定提交源码、手册页、`COPYING`、`README.md`、`NEWS` 与 `SECURITY.md` 的静态阅读和文本分析，没有安装、编译、启动或执行 libarchive、`bsdtar`、`bsdunzip`、外部解压程序或测试，没有在真实文件系统上执行任何提取、链接、权限或删除流程，没有运行任何查询、检测或隔离验证；本专题全部机制结论、默认值、失败路径与检测方向均未执行、未实测。取得日期为 2026-12-22；未检出旧版本 Git 历史，版本差异仅依据固定提交文档与当前源码/手册文本。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：专题定位与固定版本、仓库取舍与总体架构、读取入口/过滤器链、过滤器与声明长度截断、格式读取细节、写入对象生命周期、写入器分派与选项解析、磁盘提取接口与 `ARCHIVE_EXTRACT_*` 标志、POSIX 路径清理与符号链接检查、Windows 重解析点与安全前缀缓存、`bsdtar` 前端与路径改写、`bsdunzip`/匹配器/替换规则/口令读取、版本差异/失败路径/常见误解、上传与备份链路影响及防护建议、观测点/盲区/未执行声明 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-读取入口与过滤器链注释.md](拆解注释/01-读取入口与过滤器链注释.md) | `struct archive` 状态机、读取对象与 16 槽注册表、`archive_read_open1`/`choose_filters`/`choose_format`、读头/读数据/跳过、读侧选项分派、格式与过滤器全量注册、`+program` 外部程序过滤器、gzip 无 zlib 回退、`archive_read_data_into_fd` 声明长度截断（26 处节选） |
| [拆解注释/02-归档格式解析与条目构建注释.md](拆解注释/02-归档格式解析与条目构建注释.md) | `struct archive_entry` 与位图、条目清理/创建、`archive_entry_linkify` 四种策略、格式编码分派、tar 竞标/校验和/PAX/GNU sparse、zip 双读取器/本地头/路径/符号链接、7zip 竞标与读头、rar5 注册、iso9660 竞标与 Rock Ridge `SL`（26 处节选） |
| [拆解注释/03-写入器分派、条目模型与归档生成注释.md](拆解注释/03-写入器分派、条目模型与归档生成注释.md) | 写入过滤器链与写对象生命周期、写头/收尾/数据、格式与过滤器编码及名称分派、`_archive_set_option`/`parse_option`、`archive_write_open_filename`、pax/ustar/zip 写头与 gzip 写过滤器（27 处节选） |
| [拆解注释/04-磁盘提取与安全标志注释.md](拆解注释/04-磁盘提取与安全标志注释.md) | `ARCHIVE_EXTRACT_*` 标志与手册契约、`archive_read_extract`/`extract2`/`copy_data`、POSIX `restore_entry` 与硬链接/符号链接检查、路径清理、`la_mktemp`、长路径、uid/gid 查询、umask、Windows 重解析点识别/`check_symlinks_by_path`/宽字符路径清理（28 处节选） |
| [拆解注释/05-命令行前端与路径清理边界注释.md](拆解注释/05-命令行前端与路径清理边界注释.md) | `SECURITY` 宏与 `bsdtar` 默认提取标志、`-k`/`-P`/`-p`/`-U`/`--strip-components`/`--safe-writes`、`strip_components`/`strip_absolute_path`/`edit_pathname`、`tar_mode_x` 与读取主循环、`bsdtar(1)` 安全章节、`bsdunzip` 的 `make_dir`/`pathname_is_insecure`/`extract`、匹配器与 `apply_substitution`、口令读取包装（25 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心与 CLI 日志/结果/文件/子进程/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v3.8.12`、提交与许可、选取与排除范围、8 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `libarchive-v3.8.12/COPYING`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为 `v3.8.12`（`df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`），根目录 `COPYING` 主体为 BSD-2-Clause 并带例外；90 个归档文件共 2,474,246 字节、86,670 行；`build/version` 为 `3008012`；未检出旧版本历史。
2. 读第 3～4 章与 [01 注释](拆解注释/01-读取入口与过滤器链注释.md)：`archive_read_new` 与 16 槽位注册表、`archive_read_open1` 建立隐式 `none` 链底、`choose_filters` 逐层竞标且上限 25 层、`choose_format` 最高分小于 1 直接报 `Unrecognized archive format`；无签名 `+program` 首次 bid 返回 `INT_MAX`；`archive_read_data_into_fd` 以 `entry_bytes_declared` 为硬上限截断超额数据并报错。
3. 读第 5 章与 [02 注释](拆解注释/02-归档格式解析与条目构建注释.md)：`archive_entry` 用 `ae_set` 区分未设置与零值；tar 竞标/PAX 1 GiB 上限与 GNU sparse；zip 流式与可 seek 双注册、符号链接目标原样写入；7zip/rar5/iso9660 的退让与探测策略；读取器本身不做最终路径安全净化。
4. 读第 6～7 章与 [03 注释](拆解注释/03-写入器分派、条目模型与归档生成注释.md)：写对象生命周期、格式/过滤器名称与编码分派、`parse_option` 语法与模块名错误分级、`archive_write_open_filename` 的 `O_TRUNC`、pax/ustar/zip/gzip 写入实现与不支持类型/大小限制。
5. 读第 8～10 章与 [04 注释](拆解注释/04-磁盘提取与安全标志注释.md)：`archive_read_extract` 不自动追加任何 `SECURE_*`；POSIX 与 Windows 两套提取实现对绝对路径、`..`、硬链接/符号链接、`SAFE_WRITES` 与长路径的差异；开启 `SECURE_SYMLINKS` 只检查提取路径是否被既有符号链接改变，不限制新建符号链接的目标字符串。
6. 读第 11～12 章与 [05 注释](拆解注释/05-命令行前端与路径清理边界注释.md)：`bsdtar` 默认 `TIME | SECURE_SYMLINKS | SECURE_NODOTDOT`，绝对路径靠 `edit_pathname`/`strip_absolute_path` 剥离；`-P` 同时清除 `SECURITY` 并保留绝对路径；`bsdunzip` 使用独立的 `pathname_is_insecure` 拒绝绝对路径与 `..` 组件；`strip_components` 与替换规则不作用于符号链接体。
7. 读第 13～15 章与 [检测映射.md](检测映射.md)：核对版本差异的静态边界、常见误解、上传/备份防护建议；检测映射的 C1～C9 是静态行为链，第 6 节只是查询与验证方向草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证设计未执行。
8. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `libarchive/libarchive` 标签 `v3.8.12`（标签对象 `95776a77d85b34ee44024aae39ca4b3310e4a323`，解引用提交 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`，提交日期 2026-12-21）的 90 个选定文件，共 2,474,246 字节、86,670 行，单文件最大 `libarchive/archive_read_support_format_zip.c`（145,876 字节、4,927 行），行数最多 `libarchive/archive_read_support_format_7zip.c`（5,197 行、134,190 字节），全部小于 5 MB；全部文件为 LF 换行、无 CRLF、以 LF 结尾，逐文件 SHA-256 见[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、10,816 字节，SHA-256 为 `9fbb6be534b8e0eccdfc75a5501d2ef5ef93c4332a9a3b0188c3fe00ce75e87a`）。行号均相对 `上游原文/libarchive-v3.8.12/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节）、五篇逐段注释（共 132 处上游原文精确节选，代码字符未改动）与检测映射中的调用链、标志、字段、默认值、分支与差异均来自上述文件；所有读取、过滤、格式解析、写入、磁盘提取、路径清理、符号链接/硬链接处理与命令行前端语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 libarchive、`bsdtar`、`bsdunzip`、C 编译器、构建系统、zlib/bzip2/xz/zstd 等依赖或任何外部解压程序，未执行任何库调用、打包、解压、提取、权限/链接操作、测试、查询或隔离验证；未访问任何真实归档样本或外部服务（仅浅克隆固定标签并读取 Git 对象）。
- 已知缺口：未选的过滤器实现（compress、lzip、lzma、lrzip、grzip 等）、未选格式/工具/辅助源码、测试与夹具、构建/打包/CI 配置及第三方库未归档或未逐文件核对；`rar` 非 rar5、`cab`、`lha`、`xar`、`warc`、`mtree` 等读取器只覆盖节选部分，`bsdunzip` 的 `extract_file`/`extract_dir` 未节选；未检出旧版本历史，`NEWS` 只有发布日期列表，无法做版本 diff；手册 `SECURE_NODOTDOT` 条目称结尾 `..` 与标志无关总报错，而节选的 POSIX/Windows 清理代码只在设置该标志时对 `..` 报错，本专题保留差异并以源码文本为准，未运行核验；全部运行期行为、文件系统/并发影响与编译特性差异未实测。详见[机制与源码拆解.md](机制与源码拆解.md) 第 13～15 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/libarchive/libarchive>，标签 `v3.8.12`，标签对象 `95776a77d85b34ee44024aae39ca4b3310e4a323`，解引用提交 `df572f1e45fd4a43586acaf3c6778cfdbc8a83c5`，提交日期 2026-12-21，取得日期 2026-12-22。根目录 `COPYING` 为 BSD-2-Clause 式主许可（3,089 字节、65 行）并列出例外：两个 compress 过滤器文件与 `mtree.5` 另受 UC Regents 3-clause 约束，`archive_parse_date.c` 为公有领域，blake2 相关文件为 CC0/OpenSSL/Apache 2.0 三选一，构建文件许可各异；这些例外文件均未纳入本次 90 文件。对 90 个文件的 SPDX 文本扫描发现 12 个文件含 SPDX 标识：10 个 `BSD-2-Clause`、1 个 `0BSD`（`archive_read_support_format_7zip.c`）、1 个 `BSD-3-Clause`（`archive_umask.c`），其余按 `COPYING` 与各文件声明判断；本专题不作法律解释。
- 归档：`上游原文/libarchive-v3.8.12/` 下共 90 个文件、2,474,246 字节、86,670 行，按 8 组组织（根文档与手册 9 个、公共 API/条目模型与选项 12 个、读取核心与分派 16 个、格式读取器 15 个、过滤器读取器 10 个、写入器与格式/过滤器分派 11 个、磁盘写入与安全提取 6 个、命令行前端与路径处理 11 个），单文件最大 145,876 字节（`archive_read_support_format_zip.c`），全部小于 5 MB。所有文件经固定提交的 Git blob 直接读取原始字节，未复制工作区副本，未改动任何字符；全部为 LF 换行、无 CRLF、以 LF 结尾。
- 仅登记未复制：未选过滤器实现（compress、lzip、lzma、lrzip、grzip 等）、未选其他源文件与手册、`bsdcpio`/`bsdcat` 等其他工具、`examples/`、`contrib/`、测试与夹具、构建/打包/CI 配置、第三方压缩/加密库与外部程序、真实归档样本与运行环境；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样、未改动，其各自许可条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/libarchive归档解析与提取边界.md)。

## 相邻目录

- 上级导航：[文件上传](../README.md)、[Web安全](../../README.md)
- 相邻专题：[Django 5.2：2.5 MiB 上传阈值控制落盘，不拒绝大文件](../Django%205.2：2.5%20MiB%20上传阈值控制落盘，不拒绝大文件.md)（上传大小阈值与落盘，可对照声明长度与资源限制）
- 相邻专题：[Spring Boot 3.5：分别设置 multipart 单文件和整请求限额](../Spring%20Boot%203.5：分别设置%20multipart%20单文件和整请求限额.md)（multipart 限制，可对照归档条目数与展开体量控制）
- 相邻专题：[上传：用无执行代码的文本文件检查是否盲信 Content-Type](../上传：用无执行代码的文本文件检查是否盲信%20Content-Type.md)（上传类型判定，可对照归档格式识别与内容嗅探边界）
- 相邻专题：[上传修复：PHP 校验大小和检测 MIME 后存到 Web 根外](../上传修复：PHP%20校验大小和检测%20MIME%20后存到%20Web%20根外.md)（上传落盘与隔离目录，可对照提取目标根与权限隔离）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
