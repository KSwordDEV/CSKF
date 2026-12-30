# restic 加密备份与仓库恢复边界

本专题以 restic 仓库（标签 `v0.20.0`，annotated tag 对象 `6c0695bb831a7daf901cf9aaa357a94ca59eb5de`，解引用提交 `9c88ff768f10c192dc6a87619a65a16374080e33`，提交日期 2026-11-19）为样本，拆解“仓库以配置文件声明格式版本与分块多项式，密钥文件用 scrypt 派生密钥并由主密钥加密，数据块与树块经 AES-256-CTR 与 Poly1305-AES 封装后写入 pack 文件，索引文件记录块到包的映射，后端按目录布局读写对象，归档器分块去重并生成树与快照，恢复器两遍遍历重建目录与文件，校验器核对结构、包与未使用块，修复与清理命令维护索引和包集合”这条链路上，内容加密与完整性校验、密钥管理、pack 与索引布局、仓库锁、归档与恢复覆盖语义、退出码与脚本契约分别在哪些位置被约束。重点不在于“怎样完成一次备份”，而在于：哪些校验只覆盖结构存在性、哪些边界依赖口令强度与本地文件系统、哪些默认值由文档声明而与源码分支存在差异、哪些错误只是提示或可修复、哪些数据在没有口令或数据损坏时会不可恢复，以及检测方能在仓库目录、锁文件、进程参数、退出码、JSON 输出与文件时间线中看到什么，哪些结论只是静态推演。

内容全部来自公开仓库固定提交的源码、设计与手册文档、构建与版本文本及许可声明的静态阅读和文本分析。没有安装、编译、启动或执行 restic、Go 工具链、scrypt/AES/Poly1305 实现、压缩库、Make、测试套件或任何依赖；没有初始化、备份、恢复、校验、修复、清理或解锁任何仓库，没有读取、写入或删除任何真实备份数据；没有访问任何远端存储、GitHub issue/PR/release、CVE/GHSA/NVD 或外部公告。核对的是上游文件字节、SHA-256 与 Git blob SHA-1，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/数据流总览、仓库格式版本/配置文件/创建边界、密钥文件/口令派生/主密钥解封、AES-256-CTR 与 Poly1305-AES 封装校验、非打包对象加密压缩与存储标识、pack 文件布局头部与硬上限、索引文件与内存索引增量加载、后端抽象/布局/本地实现、重试/并发限流/冻结/本地缓存、仓库锁创建刷新与陈旧判定、归档流水线分块去重校验与快照落盘、恢复流水线两遍遍历覆盖策略与删除边界、校验修复与清理、命令入口/退出码/JSON 输出契约、检测衔接/已知缺口/静态边界 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-版本格式密钥派生与加密封装注释.md](拆解注释/01-版本格式密钥派生与加密封装注释.md) | `LICENSE`、`README.md`、`VERSION`、`go.mod`、`build.go`、`Makefile`、`SECURITY.md` 与 `internal/restic/config.go`、`id.go`、`blob.go`、`filetype.go` 的版本、许可、构建与公共类型；`internal/repository/crypto/kdf.go`、`crypto.go`、`buffer.go`、`internal/repository/key.go`、`filetype.go` 的 scrypt 派生、主密钥封装、密钥文件与非打包对象加密封装 |
| [拆解注释/02-pack索引与非打包对象注释.md](拆解注释/02-pack索引与非打包对象注释.md) | `internal/repository/pack/pack.go`、`blob.go`、`packedblob.go`、`internal/repository/index/index.go`、`master_index.go`、`indexmap.go`、`associated_data.go` 的 pack 头布局、块条目与索引文件、内存索引合并与关联数据；`internal/repository/repository.go`、`raw.go`、`packer_manager.go`、`repack.go`、`prune.go`、`chunker.go` 中非打包对象与 pack 读写、上传、重打包和清理边界 |
| [拆解注释/03-后端布局重试缓存与仓库锁注释.md](拆解注释/03-后端布局重试缓存与仓库锁注释.md) | `internal/backend/backend.go`、`file.go`、`http_transport.go`、`layout/*`、`local/local.go`、`retry/backend_retry.go`、`sema/backend.go`、`cache/*` 的后端接口、目录布局、本地权限、重试退避、并发信号量、冻结与缓存；`internal/repository/lock.go`、`lock_file.go` 的锁结构、创建冲突、陈旧判定、刷新与冻结 |
| [拆解注释/04-归档器恢复器与快照数据注释.md](拆解注释/04-归档器恢复器与快照数据注释.md) | `internal/archiver/archiver.go`、`file_saver.go`、`tree_saver.go`、`tree.go`、`scanner.go`、`exclude.go` 的归档结构、并发默认值、工作池、排除与扫描；`internal/data/snapshot.go`、`node.go`、`tree.go` 的快照与节点数据模型；`internal/restorer/restorer.go`、`filerestorer.go`、`fileswriter.go`、`sparsewrite.go` 与 `cmd/restic/cmd_restore.go` 的恢复选项、两遍遍历、文件写入与稀疏恢复 |
| [拆解注释/05-仓库校验修复命令与脚本契约注释.md](拆解注释/05-仓库校验修复命令与脚本契约注释.md) | `internal/checker/checker.go`、`internal/repository/checker.go`、`repair_index.go` 的结构校验、包元数据错误与索引修复；`cmd/restic/cmd_check.go`、`main.go`、`cmd_init.go`、`cmd_key_list.go`、`cmd_key_add.go` 的检查流程、退出码映射、无口令白名单、JSON 错误、初始化与密钥管理；`internal/ui/backup/json.go`、`internal/global/global.go` 与 `doc/075_scripting.rst` 的 JSON 进度、全局选项、环境变量与退出码文档 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `restic-v0.20.0`、标签对象与提交元数据、BSD 2-Clause 许可说明、全树统计与选取排除、十组体量、90 个归档文件的完整清单（路径/字节/行数）、SHA-256 清单信息、5 个文件 6 处禁用行登记、文档关系与静态边界 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `restic-v0.20.0/LICENSE`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/restic加密备份与仓库恢复边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，建立共同前提：上游固定为标签 `v0.20.0` 解引用的提交 `9c88ff768f10c192dc6a87619a65a16374080e33`（annotated tag 对象 `6c0695bb831a7daf901cf9aaa357a94ca59eb5de`，tagger `Alexander Neumann <alexander@bumpern.de>`，标签消息首行为 `v0.20.0`，含 PGP 签名块仅登记未验证；提交树 `924caad38c6159c0084af41a6992c71aac955e03`，父提交 `9d1ea09e862b2b7cc2087e84b0989435ad0a2b42`；作者与提交者均为 `Alexander Neumann <alexander@bumpern.de>`，UTC 时间 2026-11-19T11:22:02Z；主题 `Add version for 0.20.0`，正文为空，commit 不含签名头；取得与归档日期 2026-12-30）；版本声明见 `VERSION` 与 `internal/global/global.go`，`LICENSE`（1,345 字节、25 行）为 BSD 2-Clause 许可全文；全树 1,407 个条目、27,553,555 字节、145,380 行，空 0、含 CR 38、非 UTF-8 38、无末尾换行 95、不小于 5 MB 3，合规候选 1,367 个，归档 90 个、未选合规 1,277 个、非合规 40 个；归档 814,612 字节、25,186 行，单文件最大 `doc/075_scripting.rst`（65,029 字节、1,050 行），十组为版本许可构建 10、仓库格式公共类型 8、加密密钥派生 5、pack 与索引 7、repository 核心与锁 10、backend 布局缓存重试 11、归档器与恢复器 10、快照数据校验遍历文件系统 11、命令入口 10、设计与手册文档 8。
2. 读第 4～6 章，对照 [01 注释](拆解注释/01-版本格式密钥派生与加密封装注释.md)：`internal/restic/config.go` 的仓库格式版本与分块多项式字段；`internal/repository/key.go` 的密钥文件结构、scrypt 参数、主密钥加解密与 `AddKey`/`RemoveKey`/`SearchKey`；`crypto/kdf.go` 的盐长度 64 与密钥派生；`crypto/crypto.go` 的 AES-256-CTR、Poly1305-AES 认证与封装格式；`internal/repository/repository.go` 的非打包对象保存、加载与缓存；`pack/pack.go` 的 pack 头部、条目与大小字段。
3. 读第 7～11 章，对照 [02 注释](拆解注释/02-pack索引与非打包对象注释.md) 与 [03 注释](拆解注释/03-后端布局重试缓存与仓库锁注释.md)：`internal/repository/pack/pack.go` 的 `HeaderSize`、`MinHeaderSize`、`MaxHeaderSize`、`BlobType` 与条目编码；`index/index.go` 的索引文件编码与解码、`master_index.go` 的合并与查找、`indexmap.go` 的关联数据；`backend/backend.go` 的接口约定、`layout/layout_default.go` 的目录映射、`local/local.go` 的权限与永久错误、`retry/backend_retry.go` 的退避与重试、`sema/backend.go` 的连接限流、`cache/*` 的缓存目录；`lock.go` 与 `lock_file.go` 的锁类型、冲突与陈旧判定。
4. 读第 12～14 章，对照 [04 注释](拆解注释/04-归档器恢复器与快照数据注释.md) 与 [05 注释](拆解注释/05-仓库校验修复命令与脚本契约注释.md)：`internal/archiver/archiver.go` 的归档入口与并发默认值、`file_saver.go` 与 `tree_saver.go` 的工作池、`exclude.go` 与 `scanner.go` 的过滤扫描、`data/snapshot.go`/`node.go`/`tree.go` 的快照与节点；`internal/restorer/restorer.go` 的覆盖行为与两遍遍历、`filerestorer.go` 的包与文件调度、`fileswriter.go` 的句柄缓存、`sparsewrite.go` 的零块跳跃；`internal/checker/checker.go` 的树与块引用检查、`repository/checker.go` 的包元数据错误、`repair_index.go` 的索引修复。
5. 读第 15～16 章与 [检测映射.md](检测映射.md)，核对 `cmd/restic/main.go` 的退出码映射、`cmd_check.go` 的检查流程、`cmd_init.go` 与密钥命令、`internal/global/global.go` 的全局选项与环境变量、`internal/ui/backup/json.go` 的 JSON 进度、`doc/075_scripting.rst` 的退出码表，以及 C1～C9 行为链、观测层次、日志与指标、盲区与未执行的隔离验证设计；逐行原文与导读见 [拆解注释索引](拆解注释/README.md)，版本与文件清单见 [上游原文说明](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，来源与缺口见 [来源说明](../../../参考资料/来源说明/红队与对抗/restic加密备份与仓库恢复边界.md)。

## 证据状态

- 静态来源：GitHub 仓库 `restic/restic` 标签 `v0.20.0`（tag tag 对象 `6c0695bb831a7daf901cf9aaa357a94ca59eb5de`，解引用提交 `9c88ff768f10c192dc6a87619a65a16374080e33`，提交日期 2026-11-19）的 90 个选定文件（版本、许可与构建元数据 10 个（62,583 字节、1,207 行）；仓库格式与公共类型 8 个（17,692 字节、714 行）；加密、密钥派生与仓库密钥文件 5 个（19,748 字节、790 行）；pack 文件与索引对象层 7 个（61,147 字节、2,369 行）；repository 核心流程与锁 10 个（114,929 字节、3,981 行）；backend 抽象、布局、缓存与重试 11 个（48,738 字节、1,864 行）；归档器与恢复器 10 个（104,276 字节、3,827 行）；快照数据、校验、遍历与文件系统 11 个（99,659 字节、3,463 行）；命令入口 10 个（81,294 字节、2,666 行）；设计与手册文档 8 个（204,546 字节、4,305 行）），共 814,612 字节、25,186 行，单文件最大 `doc/075_scripting.rst`（65,029 字节、1,050 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,721 字节，SHA-256 为 `92960d5d711be5b890dc67451bfabb65e65f5a14f7937f74d3da15280e7f5fe1`，首行为 `1051795a62fd89217fe7dc497905c74016036989bc1d543b7204c23a7ae1fc52  restic-v0.20.0/.golangci.yml`，末行为 `1d85fd728c4d9eb86b9c979df00146a8a6691a9504ee18bb9ef5dc3a7c1e8b9e  restic-v0.20.0/internal/walker/walker.go`）。行号均相对 `上游原文/restic-v0.20.0/` 中的固定提交文件；90 个文件全部为合法 UTF-8、LF 换行、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；5 个归档文件共 6 行含上游自带的禁用字面量，逐行登记在 [上游原文/README.md](上游原文/README.md)，五篇注释节选与所有自写文档均未引用原词。全树 1,407 个条目中未选的 1,277 个合规候选与 40 个非合规条目未归档、未逐文件核对，其余 45 个归档文件未被五篇注释节选。
- 源码分析：机制主文（16 个二级章节，去代码块汉字 7,858，高于规范 6,000 硬门槛）、五篇逐段注释（节选数依次 15、15、16、17、17，均在 15～28 处范围内，合计 80 处、去重覆盖 45 个归档文件，代码字符未改动）与检测映射中的仓库格式、密钥派生、加密封装、pack 与索引布局、后端布局与重试、仓库锁、归档与恢复、结构校验、索引修复、退出码与 JSON 输出契约等调用链、常量、默认值、分支、错误文本与文档差异均来自上述固定提交文件；所有加密强度、仓库损坏恢复、锁竞争、覆盖与删除边界都属于静态推演，**未执行验证**。
- 本机实测：无。未安装、未编译、未启动或执行 restic、Go 工具链、scrypt/AES/Poly1305 实现、压缩库、Make、测试套件或任何依赖；未初始化、备份、恢复、校验、修复、清理、锁定或解锁任何仓库，未创建、读取或删除任何仓库数据与配置文件；未访问远端存储、GitHub issue/PR/release、CVE/GHSA/NVD 或任何外部公告；除只读 Git 对象访问与本地文件哈希/文本校验外，未运行任何命令、测试或隔离验证。
- 已知缺口：未选的 1,277 个合规候选（其余命令、测试、集成与 CI、平台实现与其他文档）与 40 个非合规条目未归档，其中集成测试、部分前端、压缩与远端后端实现、历史文档只按已归档引用与文档推断；五篇注释覆盖 45 个归档文件，其余 45 个归档文件只在主文与检测映射中引用；未对 v0.20.0 与更早版本做 diff，标签对象含 PGP 签名块但未验证；`doc/` 与 `internal/` 默认值和分支差异只登记不裁定；未在真实存储、文件系统、口令强度、损坏仓库或并发锁竞争环境下运行任何命令。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/restic加密备份与仓库恢复边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/restic/restic>，标签 `v0.20.0`；固定标签：`v0.20.0`（该标签是 annotated tag，标签对象 `6c0695bb831a7daf901cf9aaa357a94ca59eb5de`，tagger 为 `Alexander Neumann <alexander@bumpern.de>`，标签消息首行为 `v0.20.0`，含 PGP 签名块（仅登记存在，签名未验证）。）；解引用提交：`9c88ff768f10c192dc6a87619a65a16374080e33`；提交树：`924caad38c6159c0084af41a6992c71aac955e03`；父提交：`9d1ea09e862b2b7cc2087e84b0989435ad0a2b42`；作者与提交者：作者 `Alexander Neumann <alexander@bumpern.de>`（2026-11-19T12:22:02+01:00，UTC 2026-11-19T11:22:02Z）；提交者 `Alexander Neumann <alexander@bumpern.de>`（2026-11-19T12:22:02+01:00，UTC 2026-11-19T11:22:02Z）；提交主题：`Add version for 0.20.0`；正文：空；commit 对象不含签名头；取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支。`LICENSE`（1,345 字节、25 行）为 BSD 2-Clause License 全文，版权行为 `Copyright (c) 2014, Alexander Neumann`；归档内未包含其它许可或 NOTICE 文件。 所选文件保持原样，未改动任何字符。
- 归档：`上游原文/restic-v0.20.0/` 共 90 个文件、814,612 字节、25,186 行，单文件最大 `doc/075_scripting.rst`（65,029 字节、1,050 行），全部小于 5 MB；全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核；全部为合法 UTF-8、LF 换行、无 BOM、无 CR、非空、有末尾换行；5 个归档文件 6 行含上游自带禁用字面量，节选与自写文档均已避开。`SHA256SUMS.txt` 90 行、9,721 字节，自身 SHA-256 为 `92960d5d711be5b890dc67451bfabb65e65f5a14f7937f74d3da15280e7f5fe1`。
- 仅登记未复制：1,277 个未选合规候选与 40 个非合规条目（覆盖其余命令、测试、集成、CI、平台分支与其他文档）、构建与测试工具链、第三方系统组件、检测规则语法与外部公告；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/restic加密备份与仓库恢复边界.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
