# SQLite 查询解析与存储边界：上游原文归档说明

本目录保存 SQLite 固定标签 `version-3.55.0` 的选定上游原文。上游仓库为 <https://github.com/sqlite/sqlite>；标签 `version-3.55.0` 是 lightweight tag，直接指向提交 `65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`，不是 annotated tag 对象。归档目录为 `sqlite-version-3.55.0/`，共 90 个文件，均按 `git cat-file blob` 从本地只读克隆的对象库原样写出，保持原始字节，未补换行、未转码。

本说明全部为固定提交的静态阅读与字节统计结果；未安装 SQLite，未执行构建、测试、CLI、SQL 或任何载荷，未实测行为，也未做网络探测或签名验证。

## 一、版本、标签与提交元数据

- 上游仓库 URL：<https://github.com/sqlite/sqlite>。本地只读克隆 `sub_sqlite` 的工作树状态为 `## HEAD (no branch)`。
- 标签：`version-3.55.0`。`git -C sub_sqlite cat-file -t refs/tags/version-3.55.0` 返回 `commit`，说明它是 lightweight tag，没有独立 tag 对象、没有 tagger、没有标签时间戳、没有标签消息、没有标签签名。同一提交上还有 `release` 与 `major-release` 两个标签，类型同样都是 `commit`（lightweight tag），均直接指向该提交。因此本说明不写 tag 对象哈希、tagger 或标签时间，也不把标签称为已签名对象。
- 固定提交：`65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`（`git -C sub_sqlite rev-parse HEAD` 与 `git -C sub_sqlite rev-parse refs/tags/version-3.55.0^{commit}` 结果一致）。
- commit 原始对象：tree `1aa4f2dc346ed7878b6c312ff111022511e0c0bb`；parent `a8226b4e885c1deb130364060328b397d861d474`（浅克隆的日志可能不显示父提交，此处以 `git cat-file -p HEAD` 读到的 commit 对象为准）。
- 作者与提交者均为 `drh <>`；作者时间与提交时间均为 `1796653119 +0000`，换算 UTC 为 `2026-12-07T14:18:39Z`。提交主题为 `Version 3.55.0`，正文为 `FossilOrigin-Name: c63252be05c68d554991a6c822b67595ea358916c16f2c27d1c611000e56a985`。commit 原始对象未见签名；即使存在签名也未验证，本文不作签名有效声明。
- 取得与归档日期：2026-12-23。

版本声明入口：树内 `VERSION` L1 为 `3.55.0`；`manifest.uuid` L1 为 Fossil 官方 check-in 名 `c63252be05c68d554991a6c822b67595ea358916c16f2c27d1c611000e56a985`，与提交正文的 `FossilOrigin-Name` 一致；`README.md` L16-28 说明 GitHub 上的仓库是 Fossil 的镜像，Git 对象名与官方 check-in 名不同，官方名应看提交页脚或树根 `manifest.uuid`；`src/sqlite.h.in` L149-151 仍是模板占位符 `--VERS--`、`--VERSION-NUMBER--`、`--SOURCE-ID--`，由构建过程替换而不会在源码树中直接写死版本号。

## 二、许可文件

根目录许可文件 `LICENSE.md` 已按原始字节归档：85 行、3,829 字节，合法 UTF-8、无 CR、有末尾换行，首行为 `License Information`。文件第 1-38 行声明主要 SQLite 源码、测试、扩展及 `sqlite3.c`/`sqlite3.h` 构建产物属于公共领域，并列出作者放弃版权的祝福语块；第 40-85 行说明仓库中为配置与构建便利附带少量非公共领域脚本（`configure`、`autosetup/`、`autoconf/`），这些脚本使用 BSD 风格许可且不进入核心构建产物，并给出删除后剩余部分为公共领域的文本说明。本专题只做许可文本的静态摘录与归档，不作法律解释。

## 三、全树统计口径与结果

统计基于 `git ls-tree -r -z HEAD` 的全部树条目（含 blob 与 gitlink），并从对象库用 `git cat-file --batch` 读取原始字节；行数按 Python `splitlines()` 计数；禁用标记词按 7 个固定字面量逐行匹配。

- 树条目：2332 个，全部为 blob（`type` 分布 `{'blob': 2332}`）；mode 分布：`100644` 2307 个、`100755` 25 个；没有 `120000` 符号链接，也没有 `160000` gitlink。
- 全部 blob 总字节：114,427,958 字节；总行数：1,270,668 行。
- 含 CR 文件 19 个；空文件 0 个；非合法 UTF-8 文件 15 个；字节数不小于 5,000,000 的文件 5 个。
- 无末尾换行：在合法 UTF-8 文本口径下为 2 个（`.fossil-settings/binary-glob`、`art/sqlite370.eps`）；若把非 UTF-8 二进制也算入，则全部 blob 中无 LF 结尾为 15 个。归档 90 个文件均不是这些文件。
- 合规候选（mode 为 100644/100755、合法 UTF-8、无 CR、非空、小于 5,000,000 字节）：2312 个；本专题归档 90 个；未选候选 2222 个。
- 全树禁用字面量：93 个文件、317 行；归档 90 个文件中有 18 个文件、32 行（逐行登记见第七节）。
- 含禁用标记词的路径：全树有 0 个路径包含禁用标记词，均未选入归档；本文不写出这些路径的字面量。

## 四、归档统计与选取原则

归档共 90 个文件、8,409,684 字节、239,090 行；全部为合法 UTF-8、无 UTF-8 BOM、无 CR、非空、字节数严格小于 5,000,000，且全部有末尾换行（归档无末尾换行文件 0 个）。单文件最大为 `src/sqlite.h.in`，562,730 字节、11,527 行。

选取原则是按机制链条分组覆盖，而不是只挑最大文件：根目录许可、版本与构建元数据 5 个；官方机制文档 6 个；公共接口、限制与核心头 10 个；SQL 词法、语法、AST 与语句语义 11 个；查询规划、VDBE 与排序执行 11 个；B-tree、Pager/WAL、缓存、VFS 与事务 14 个；连接、PRAGMA、授权与外键边界 7 个；JSON、FTS5、RTree、Session、Recover 与 VFS 扩展 11 个；CLI、代码生成、页格式工具与测试入口 15 个。每个文件都用 `sha1("blob " + 十进制字节数 + "\0" + 原始字节)` 与固定提交树中的 blob SHA-1 逐文件比对一致。

未归档分布（2222 个合规候选）：

| 顶层目录或类别 | 未选候选数 | 未选原因 |
| --- | --- | --- |
| `test` | 1313 | 测试脚本数量大，仅保留代表性入口与损坏、WAL、授权、扩展、PRAGMA 测试 |
| `ext` | 655 | 扩展源码众多，仅保留 JSON/FTS5/RTree/Session/Recover/vfstrace 等代表文件 |
| `src` | 99 | 核心源码中未纳入归档的其余文件，留待按主文机制主题补充 |
| `tool` | 87 | 仅保留 lemon、mkkeywordhash、showdb、showwal、fuzzershell 等代表工具 |
| `autosetup` | 22 | 第三方配置脚本，属于非公共领域构建依赖，不在机制主线 |
| `autoconf` | 15 | legacy 配置脚本，属于非公共领域构建依赖，不在机制主线 |
| `(root)` | 13 | 根目录其余构建/配置/文档文件，不在机制主线 |
| `doc` | 7 | 仅保留机制文档，其余历史或外围文档未选 |
| `mptest` | 6 | 多进程测试夹具，不在机制主线 |
| `.fossil-settings` | 3 | Fossil 仓库配置，非 SQLite 机制代码 |
| `art` | 1 | 图形资源文件，非机制代码 |
| `contrib` | 1 | 外围贡献代码，不在机制主线 |

此外，全树中 15 个非合法 UTF-8 文件、19 个含 CR 文件、5 个不小于 5MB 文件，以及合法 UTF-8 但无末尾换行的 `.fossil-settings/binary-glob` 与 `art/sqlite370.eps` 均未选入归档；树中不存在符号链接与 gitlink。归档原文不修改内容，因此 18 个归档文件中上游自带的禁用标记词按原样保留，但五篇注释节选与所有自写文档均已避开这些行。

## 五、分组体量与完整文件清单

### 根目录、许可、版本与构建元数据（5 个文件，36,683 字节，871 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `LICENSE.md` | 3,829 | 85 |
| `README.md` | 21,275 | 429 |
| `VERSION` | 7 | 1 |
| `manifest.uuid` | 65 | 1 |
| `Makefile.in` | 11,507 | 355 |

小计：5 个文件，36,683 字节，871 行。

### 官方机制文档与不变量（6 个文件，35,352 字节，774 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `doc/trusted-schema.md` | 6,453 | 142 |
| `doc/pager-invariants.txt` | 3,532 | 76 |
| `doc/wal-lock.md` | 3,654 | 88 |
| `doc/vfs-shm.txt` | 5,525 | 130 |
| `doc/vdbesort-memory.md` | 2,248 | 49 |
| `doc/jsonb.md` | 13,940 | 289 |

小计：6 个文件，35,352 字节，774 行。

### 公共接口、限制与核心头（10 个文件，995,745 字节，21,513 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `src/sqlite.h.in` | 562,730 | 11,527 |
| `src/sqlite3ext.h` | 39,547 | 745 |
| `src/sqliteLimit.h` | 11,035 | 325 |
| `src/sqliteInt.h` | 264,656 | 6,088 |
| `src/vdbe.h` | 17,394 | 446 |
| `src/vdbeInt.h` | 33,244 | 769 |
| `src/btree.h` | 17,269 | 435 |
| `src/btreeInt.h` | 34,151 | 747 |
| `src/pager.h` | 9,482 | 267 |
| `src/wal.h` | 6,237 | 164 |

小计：10 个文件，995,745 字节，21,513 行。

### SQL 词法、语法、AST 与语句语义（11 个文件，1,334,049 字节，37,064 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `src/tokenize.c` | 29,527 | 899 |
| `src/parse.y` | 76,959 | 2,176 |
| `src/expr.c` | 288,127 | 8,202 |
| `src/resolve.c` | 90,472 | 2,451 |
| `src/walker.c` | 8,716 | 274 |
| `src/build.c` | 201,302 | 5,966 |
| `src/select.c` | 354,393 | 9,491 |
| `src/insert.c` | 135,662 | 3,534 |
| `src/update.c` | 51,608 | 1,393 |
| `src/delete.c` | 39,989 | 1,037 |
| `src/trigger.c` | 57,294 | 1,641 |

小计：11 个文件，1,334,049 字节，37,064 行。

### 查询规划、VDBE 与排序执行（11 个文件，1,441,727 字节，40,939 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `src/whereInt.h` | 31,734 | 668 |
| `src/where.c` | 309,393 | 8,177 |
| `src/wherecode.c` | 125,091 | 3,178 |
| `src/whereexpr.c` | 77,860 | 2,070 |
| `src/analyze.c` | 70,605 | 2,012 |
| `src/prepare.c` | 39,188 | 1,128 |
| `src/vdbe.c` | 332,195 | 9,744 |
| `src/vdbeaux.c` | 190,095 | 5,894 |
| `src/vdbeapi.c` | 85,463 | 2,790 |
| `src/vdbemem.c` | 76,447 | 2,330 |
| `src/vdbesort.c` | 103,656 | 2,948 |

小计：11 个文件，1,441,727 字节，40,939 行。

### B-tree、Pager/WAL、缓存、VFS 与事务（14 个文件，1,589,177 字节，44,969 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `src/btree.c` | 409,895 | 11,698 |
| `src/pager.c` | 306,678 | 7,944 |
| `src/wal.c` | 185,662 | 4,829 |
| `src/pcache.c` | 31,437 | 936 |
| `src/pcache1.c` | 46,606 | 1,321 |
| `src/memjournal.c` | 13,950 | 440 |
| `src/memdb.c` | 27,509 | 943 |
| `src/os.c` | 14,259 | 456 |
| `src/os.h` | 9,393 | 225 |
| `src/os_unix.c` | 296,699 | 8,611 |
| `src/os_win.c` | 176,147 | 5,370 |
| `src/backup.c` | 28,307 | 803 |
| `src/loadext.c` | 25,767 | 959 |
| `src/vacuum.c` | 16,868 | 434 |

小计：14 个文件，1,589,177 字节，44,969 行。

### 连接、PRAGMA、授权与外键边界（7 个文件，459,142 字节，13,446 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `src/main.c` | 175,064 | 5,334 |
| `src/pragma.c` | 113,406 | 3,166 |
| `src/auth.c` | 9,316 | 279 |
| `src/fkey.c` | 67,790 | 1,683 |
| `src/attach.c` | 19,647 | 643 |
| `src/printf.c` | 55,578 | 1,749 |
| `src/utf.c` | 18,341 | 592 |

小计：7 个文件，459,142 字节，13,446 行。

### JSON、FTS5、RTree、Session、Recover 与 VFS 扩展（11 个文件，1,425,509 字节，44,149 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `src/json.c` | 189,125 | 6,044 |
| `ext/fts5/fts5.h` | 33,442 | 754 |
| `ext/fts5/fts5_main.c` | 123,369 | 3,959 |
| `ext/fts5/fts5_index.c` | 314,154 | 9,907 |
| `ext/fts5/fts5_expr.c` | 94,835 | 3,313 |
| `ext/fts5/fts5_tokenize.c` | 40,642 | 1,491 |
| `ext/rtree/rtree.c` | 145,305 | 4,583 |
| `ext/session/sqlite3session.h` | 95,634 | 2,121 |
| `ext/session/sqlite3session.c` | 248,034 | 7,734 |
| `ext/recover/sqlite3recover.c` | 94,706 | 3,019 |
| `ext/misc/vfstrace.c` | 46,263 | 1,224 |

小计：11 个文件，1,425,509 字节，44,149 行。

### CLI、代码生成、页格式工具与测试入口（15 个文件，1,092,300 字节，35,365 行）

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `src/shell.c.in` | 528,293 | 16,066 |
| `tool/lemon.c` | 186,820 | 6,073 |
| `tool/mkkeywordhash.c` | 26,768 | 722 |
| `tool/showdb.c` | 39,605 | 1,420 |
| `tool/showwal.c` | 17,092 | 641 |
| `tool/fuzzershell.c` | 41,232 | 1,268 |
| `doc/testrunner.md` | 15,100 | 454 |
| `test/veryquick.test` | 587 | 18 |
| `test/permutations.test` | 41,572 | 1,277 |
| `test/auth.test` | 67,746 | 2,703 |
| `test/corrupt.test` | 10,698 | 349 |
| `test/corruptC.test` | 12,268 | 428 |
| `test/wal.test` | 44,030 | 1,550 |
| `test/loadext.test` | 8,215 | 302 |
| `test/pragma.test` | 52,274 | 2,094 |

小计：15 个文件，1,092,300 字节，35,365 行。

总计：90 个文件，8,409,684 字节，239,090 行；最大文件 `src/sqlite.h.in` 562,730 字节、11,527 行。上表每一行的路径都是相对 tagdir `sqlite-version-3.55.0/` 的路径，不含 `上游原文/` 前缀。

## 六、SHA-256 清单

`SHA256SUMS.txt` 位于本目录顶层，共 90 行、9,286 字节，自身 SHA-256 为 `dc3943152839555f12e47ea7d94545db3eeecc32cb71d8a4bf0b370fbebd0b22`。文件为 UTF-8 无 BOM、LF 换行、末尾有换行，每行格式为 64 位小写十六进制 SHA-256、两个空格、以 `sqlite-version-3.55.0/` 开头的相对路径，按完整路径码点排序；不包含 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身。

- 首行：`c9053892d578840a196d588ff68baa9bc0f5240eb215fb9cf91cd6b0b3209305  sqlite-version-3.55.0/LICENSE.md`
- 末行：`9c5ce6034f5c1355b8d18eb55974fd3bb5b54dc03811a72288ca8c358ac79ad1  sqlite-version-3.55.0/tool/showwal.c`

复验方式：在本目录执行 `sha256sum -c SHA256SUMS.txt`（或使用等价的本地哈希校验脚本），90 个路径均应报告 OK。清单中每个哈希都来自对应归档文件的实际 SHA-256，路径集合与 90 个归档文件完全一致；本专题未把上游签名或哈希链当作已验证真实性。

## 七、归档禁用行登记

以下逐文件登记归档原文中带有 7 个禁用字面量的行号。为遵守自写文档约束，此处只写行号、不复写原词；归档原文保持原样，五篇拆解注释的节选区间与讲解均避开这些行，自写文档也不含这些字面量。

- `ext/fts5/fts5_expr.c`：归档禁用行号 3044。
- `ext/fts5/fts5_index.c`：归档禁用行号 462、1311、3554、4584、6057、8958。
- `ext/fts5/fts5_main.c`：归档禁用行号 1111。
- `ext/session/sqlite3session.c`：归档禁用行号 401、444、4704。
- `ext/session/sqlite3session.h`：归档禁用行号 865。
- `src/btree.c`：归档禁用行号 6319。
- `src/btree.h`：归档禁用行号 19。
- `src/build.c`：归档禁用行号 4357、4358。
- `src/delete.c`：归档禁用行号 786。
- `src/fkey.c`：归档禁用行号 98。
- `src/os_win.c`：归档禁用行号 3192、3193、3347、3968。
- `src/pager.c`：归档禁用行号 2597、2760、5975。
- `src/select.c`：归档禁用行号 3956、4477。
- `src/shell.c.in`：归档禁用行号 2649。
- `src/vdbe.c`：归档禁用行号 5951。
- `src/vdbemem.c`：归档禁用行号 1631。
- `src/where.c`：归档禁用行号 3107。
- `test/corruptC.test`：归档禁用行号 411。

## 八、无末尾换行清单

归档 90 个文件全部有末尾换行，无末尾换行文件 0 个，因此不存在需要逐一点名的归档无换行文件，也不存在补换行问题。全树范围内合法 UTF-8 但无末尾换行的两个文件 `.fossil-settings/binary-glob` 与 `art/sqlite370.eps` 均未归档；若把非 UTF-8 二进制计入，全部 blob 中无末尾换行为 15 个，同样未被归档。

## 九、取得方式与校验

1. 取得方式：使用固定提交的本地只读克隆 `sub_sqlite`，不修改克隆、不做任何 git 写操作；元数据通过 `git rev-parse HEAD`、`git cat-file -t`、`git cat-file -p`、`git show-ref --tags`、`git status --short --branch` 等只读命令核对。
2. 写入方式：对选定的 90 个路径逐个执行 `git cat-file blob HEAD:<路径>` 读取对象库原始字节并直接写入 `sqlite-version-3.55.0/<路径>`，不经过工作区文件复制，避免行尾转换；写完后逐文件复核字节与 blob SHA-1、SHA-256 一致。
3. 统计与清单：本地 Python 脚本（工作区 `b13_sqlite_scan.py`、`b13_sqlite_build_archive.py` 等）重新统计全树、归档体量、禁用行、无末尾换行与 SHA-256 清单，结果保存在工作区 `b13_sqlite_stats.json` 与 `b13_sqlite_inventory.json`。本专题只运行了自写的文本统计/生成/校验脚本，以及只读 git 命令；未运行 SQLite 构建、测试、CLI、扩展或任何载荷。
4. 校验结果：归档 90 个文件与固定提交 blob 逐字节一致，blob SHA-1 与 SHA-256 全部匹配；90 个文件均合法 UTF-8、无 CR、无 BOM、非空、小于 5MB 且有末尾换行。

## 十、相关入口与静态边界

- [专题 README](../README.md)
- [机制与源码拆解](../机制与源码拆解.md)
- [检测映射](../检测映射.md)
- [拆解注释索引](../拆解注释/README.md)
- [SHA-256 清单](SHA256SUMS.txt)
- [来源说明](../../../../参考资料/来源说明/红队与对抗/SQLite查询解析与存储边界.md)

静态边界：本目录与专题全部结论来自固定标签 `version-3.55.0`（提交 `65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`）的静态阅读；未安装 SQLite，未执行编译、链接、测试、Tcl 运行、CLI、SQL 解析或扩展加载，未实测任何行为；未验证提交签名或任何外部页面，也未访问网络获取额外公告。

<!-- kb-navigation:start -->

- [sqlite-version-3.55.0/](sqlite-version-3.55.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
