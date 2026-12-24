# Git 协议解析与仓库边界

本专题以 Git 上游仓库（标签 `v2.98.0`，annotated tag 对象 `b60b2389f55791d8feaca2ecfc362d3a745eb110`，解引用提交 `dec13ab65fd1479d0d70a320aeac692fd289dcf2`，提交日期 2026-12-21）为唯一文本样本，拆解“对端字节、传输 URL、引用名、对象数据与仓库元数据进入 Git 客户端、服务端、钩子与文件系统”之后，在 pkt-line 帧与 sideband 分用、协议版本协商与 v2 能力分派、传输发现与协议白名单、fetch/push 协商与 packfile-uri、upload-pack 与 receive-pack 状态机、pack 索引与 delta 重放、对象库与 alternates、fsck、引用与 reftable、配置包含与仓库所有权、忽略与属性匹配、worktree 与子模块、凭据与 HTTP 客户端/后端等环节的检查点与边界。专题重点不在“怎样使用 Git 命令”，而在“线协议字节如何被解释为请求与能力、权限与对象边界在哪一行被判断、异常输入落到哪个错误分支、文件与日志能证明什么、哪些结论只是静态推演”。

全部内容来自固定提交的源码、协议与格式文档、许可文本的静态阅读、字节归档、哈希核对与行号分析。未安装、未编译、未启动或执行 Git、git-upload-pack、git-receive-pack、git-http-backend、任何依赖、构建工具、测试、模糊器或网络探测；没有运行任何取回、推送、钩子、认证、HTTP 交互；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、归档取舍与全树统计、pkt-line 与 sideband、版本协商与 v2 分派、传输发现与协议白名单、fetch/push 协商、upload-pack、receive-pack、pack 编解码、对象库与 alternates、fsck、引用与 reftable、配置/忽略属性/路径、worktree/子模块/bundle/shallow/replace、钩子/凭据/HTTP、检测衔接与缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法及证据状态 |
| [拆解注释/01-协议帧版本协商与传输边界注释.md](拆解注释/01-协议帧版本协商与传输边界注释.md) | `pkt-line.c`/`pkt-line.h` 长度常量与读取拒绝、sideband 分用与分片、`protocol.c` 与 `protocol-caps.c` 版本/能力、`serve.c` 能力表与命令分派、`ls-refs.c` 参数解析、`connect.c` URL 与协议白名单、`transport.c` 允许策略、`transport-helper.c` 与 `remote-curl.c` 的 helper/HTTP 客户端边界，附 `gitprotocol-v2.adoc` 对应章节（25 处节选） |
| [拆解注释/02-取回推送与pack编解码注释.md](拆解注释/02-取回推送与pack编解码注释.md) | `upload-pack.c` 状态机与 want/want-ref 校验、`fetch-pack.c` 请求与 ready 顺序、`send-pack.c` 证书与 nonce、`builtin/receive-pack.c` 隐藏引用/原子执行/命令顺序、`packfile.c`/`pack-write.c`/`pack-check.c` 索引与 CRC、`patch-delta.c` 重放边界、`index-pack`/`unpack-objects`/`pack-objects` 与 `midx.c`（27 处节选） |
| [拆解注释/03-对象库引用与reftable注释.md](拆解注释/03-对象库引用与reftable注释.md) | `object-file.c` loose 头/落盘/流校验、`odb/source-loose.c` 写入与 fsck、`odb/source-files.c` alternates、`tmp-objdir.c` 隔离目录、`fsck.c` 树/头/blob 检查、`refs.c` 引用名与事务、`refs/files-backend.c` 事务与竞争容错、`refs/packed-backend.c` 头/缓冲、reftable 块/记录/footer/writer/stack 与后端读取（27 处节选） |
| [拆解注释/04-配置路径与仓库边界注释.md](拆解注释/04-配置路径与仓库边界注释.md) | `config.c` 包含路径/条件/行长、`setup.c` HEAD/gitfile/所有权/仓库发现、`dir.c` 忽略文件、`attr.c` 属性行/文件/blob、`wildmatch.c` 通配、`pathspec.c` 仓库外拒绝、子模块名与 URL 校验、`worktree.c` 校验与清理、`urlmatch.c` 规范化、`bundle.c` 头部与 prerequisite、`shallow.c` 读取，附 gitignore/gitattributes 文档（26 处节选） |
| [拆解注释/05-钩子凭据HTTP与边界注释.md](拆解注释/05-钩子凭据HTTP与边界注释.md) | `hook.c` 发现与并行调度、`run-command.c` 命令准备、`credential.c` 匹配/读写/helper/URL 拆解、`http.c` 脱敏/结果处理/重定向/限流/下载、`http-backend.c` 服务选择/缓冲/路由/导出检查、`promisor-remote.c` 接受策略、`bundle.c` 导入、`shallow.c` 浅边界输出（24 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定标签元数据、许可文本、全树扫描统计、五组体量、90 个归档文件完整清单（路径/字节/行数/SHA-256 摘要）、禁用字面量逐文件逐行登记、无末尾换行清单、校验说明与复验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`，格式为 `git-v2.98.0/<路径>`，按路径码点排序 |
| [来源说明](../../参考资料/来源说明/红队与对抗/Git协议解析与仓库边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：固定标签 `v2.98.0` 解引用提交、全树 4,881 个条目与 4,880 个 blob 的扫描结果、90 个归档文件的选取口径、`SHA256SUMS.txt` 校验方式与静态阅读边界。
2. 再读主文第 3～5 章，掌握 pkt-line 帧与 sideband、协议版本协商与 v2 能力分派、传输发现与协议白名单；可配合 [01 注释](拆解注释/01-协议帧版本协商与传输边界注释.md) 逐段核对原文。
3. 接着读主文第 6～9 章，理解 fetch/push 协商、upload-pack 与 receive-pack 状态机、pack 头/索引/CRC/delta 重放与完整性验证；可配合 [02 注释](拆解注释/02-取回推送与pack编解码注释.md)。
4. 然后读主文第 10～12 章，掌握 loose/packed 对象、alternates 与隔离目录、fsck 检查、引用规则、files/packed 后端与 reftable；可配合 [03 注释](拆解注释/03-对象库引用与reftable注释.md)。
5. 之后读主文第 13～15 章，理解配置包含与仓库所有权、忽略属性与路径匹配、worktree、子模块、URL 匹配、bundle/shallow/replace、钩子、凭据与 HTTP 客户端/后端；可配合 [04 注释](拆解注释/04-配置路径与仓库边界注释.md) 与 [05 注释](拆解注释/05-钩子凭据HTTP与边界注释.md)。
6. 最后读主文第 16 章与 [检测映射.md](检测映射.md)，把观测层次、C1～C9 行为链、盲区与隔离验证设计对应起来；所有查询与验证方向均未执行、未实测，不得直接当作可部署规则使用。需要核对单个节选时，从 [拆解注释/README.md](拆解注释/README.md) 查覆盖文件与行号范围，再从 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 复核字节与哈希。

## 证据状态

- 证据来源：固定提交 `dec13ab65fd1479d0d70a320aeac692fd289dcf2` 上树 `6a55152821aa09d3e2df6e22624f333ac7595606` 的 90 个归档文件，均为合法 UTF-8、无 CR、非空、小于 5,000,000 字节；无末尾换行为 0 个文件，90 个归档文件均以换行字节结束，行尾为 LF。
- 归档统计：90 个文件、2,969,777 字节、105,109 行；单文件最大 `builtin/pack-objects.c`（155,161 字节、5,584 行）；五组体量见 [上游原文/README.md](上游原文/README.md)。
- 全树扫描：4,881 个条目（4,880 个 blob，含 3 个 `120000` 符号链接 blob，另 1 个 `160000` gitlink），blob 合计 51,863,928 字节、1,742,760 行；全树含 CR 文件 7 个、空文件 15 个、非合法 UTF-8 文件 24 个、无末尾换行文件 20 个、达到或超过 5,000,000 字节的文件 0 个。
- 校验状态：`SHA256SUMS.txt` 90 行、8,548 字节，自身 SHA-256 `45eebf49329d2c8788647770477ceddfacb9ddb034dd4032e951363fc4f0a074`；首行与末行登记于 [上游原文/README.md](上游原文/README.md)，格式为两空格分隔与 `git-v2.98.0/` 前缀。
- 禁用语汇：归档中 15 个文件、30 行命中，其中 K1 25 行、K2 2 行、K6 3 行，逐文件逐行登记于 [上游原文/README.md](上游原文/README.md)；五篇注释共 129 处节选、覆盖 58 个归档文件，节选已逐行核验避开命中行；全部自写 Markdown 仅用 K1～K7 类别码，禁用字面量为 0。
- 证据性质：全部为静态阅读、文本哈希与行号核对；未安装、未编译、未启动或执行 Git、git-upload-pack、git-receive-pack、git-http-backend、任何依赖或测试，未执行、未实测任何行为链、查询或规则；PGP 标签签名未验证，未访问外部网页、公告、缺陷库或漏洞数据库。

## 来源与许可摘要

- 上游：`<https://github.com/git/git>`，标签 `v2.98.0`（annotated tag 对象 `b60b2389f55791d8feaca2ecfc362d3a745eb110`，解引用提交 `dec13ab65fd1479d0d70a320aeac692fd289dcf2`，提交日期 2026-12-21），取得与归档日期 2026-12-23。
- 许可：归档保留 `COPYING` 与 `LGPL-2.1` 原始字节，其中 `COPYING` 为 GPL-2.0 文本、`LGPL-2.1` 为 LGPL-2.1 文本；归档原文、逐行节选与中文注释的再分发应保留版权与许可声明。本专题未对许可文本作法律解释，也未验证标签 PGP 签名。
- 版本说明：标签名 `v2.98.0`、标签消息 `Git 2.98`、提交消息 `Git 2.98` 与 `GIT-VERSION-GEN` 第 3 行 `DEF_VER=v2.98.0` 一致；标签对象为 annotated tag，附 PGP 签名块；提交 `dec13ab65fd1479d0d70a320aeac692fd289dcf2` 的消息另含 `Signed-off-by` 行，不含 PGP 签名文本。
- 更多细节见 [来源说明](../../参考资料/来源说明/红队与对抗/Git协议解析与仓库边界.md)、[上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 相邻目录

- 同级相关专题：[Python 安全接口](../Python安全接口/README.md)
- 方法参考专题：[curl 请求解析与传输认证边界](../../Web安全/HTTP协议/curl请求解析与传输认证边界/README.md)、[Zstandard 帧解析与解压边界](../../Web安全/编码与解析/Zstandard帧解析与解压边界/README.md)
- 上级领域：[知识库](../../README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
