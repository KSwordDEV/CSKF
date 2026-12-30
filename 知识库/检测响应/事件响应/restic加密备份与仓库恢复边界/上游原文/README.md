# restic 加密备份与仓库恢复边界 上游原文说明（v0.20.0，固定提交归档）

本页记录 restic 加密备份与仓库恢复边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `restic-v0.20.0` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/restic/restic>
- 固定标签：`v0.20.0`（该标签是 annotated tag，标签对象 `6c0695bb831a7daf901cf9aaa357a94ca59eb5de`，tagger 为 `Alexander Neumann <alexander@bumpern.de>`，标签消息首行为 `v0.20.0`，含 PGP 签名块（仅登记存在，签名未验证）。）
- 解引用提交：`9c88ff768f10c192dc6a87619a65a16374080e33`
- 提交树：`924caad38c6159c0084af41a6992c71aac955e03`；父提交：`9d1ea09e862b2b7cc2087e84b0989435ad0a2b42`
- 作者与提交者：作者 `Alexander Neumann <alexander@bumpern.de>`（2026-11-19T12:22:02+01:00，UTC 2026-11-19T11:22:02Z）；提交者 `Alexander Neumann <alexander@bumpern.de>`（2026-11-19T12:22:02+01:00，UTC 2026-11-19T11:22:02Z）
- 提交主题：`Add version for 0.20.0`；正文：空；commit 对象不含签名头
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：根目录 VERSION 文件（1 行，内容 0.20.0）与归档内 internal/global/global.go 第 37 行 const Version 常量 0.20.0；cmd/restic/main.go 第 177-178 行以 global.Version 写调试日志；构建脚本 build.go 第 415-420 行把 git describe 结果以 -ldflags -X main.version 形式注入 main.version，与 internal/global 常量分属两条路径
- 归档体量：90 个文件、814,612 字节、25,186 行；单文件最大 `doc/075_scripting.rst`（65,029 字节、1,050 行）

## 二、许可与项目声明

- `LICENSE`（1,345 字节、25 行）
- 根目录 LICENSE（1,345 字节、25 行）为 BSD 2-Clause License，版权行为 Copyright (c) 2014, Alexander Neumann；归档内未包含其它许可或 NOTICE 文件
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **1,407** 个条目（blob 1,407 个，gitlink 0 个，符号链接 0 个）；blob 总字节 **27,553,555**，合法 UTF-8 文本按 `splitlines()` 计 **145,380** 行
- 全树属性：空文件 0 个；含 CR 38 个；非合法 UTF-8 38 个；非空且无末尾换行 95 个（含非 UTF-8 原始字节）；含 BOM 0 个；大小不低于 5,000,000 字节 3 个；路径含禁用字面量 0 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **1,367** 个；本专题归档 **90** 个，未选合规候选 **1,277** 个；未选条目合计 **1,317** 个（含 40 个非合规条目）
- 归档体量：90 个文件、814,612 字节、25,186 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 85 个、482 行；归档内含禁用字面量的文件 5 个、6 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本、许可与构建元数据 | 10 | 62,583 | 1,207 |
| 2. 仓库格式与公共类型 | 8 | 17,692 | 714 |
| 3. 加密、密钥派生与仓库密钥文件 | 5 | 19,748 | 790 |
| 4. pack 文件与索引对象层 | 7 | 61,147 | 2,369 |
| 5. repository 核心流程与锁 | 10 | 114,929 | 3,981 |
| 6. backend 抽象、布局、缓存与重试 | 11 | 48,738 | 1,864 |
| 7. 归档器与恢复器 | 10 | 104,276 | 3,827 |
| 8. 快照数据、校验、遍历与文件系统 | 11 | 99,659 | 3,463 |
| 9. 命令入口 | 10 | 81,294 | 2,666 |
| 10. 设计与手册文档 | 8 | 204,546 | 4,305 |
| 合计 | 90 | 814,612 | 25,186 |

## 五、90 个归档文件清单

### 5.1 版本、许可与构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `README.md` | 5,801 | 113 |
| `LICENSE` | 1,345 | 25 |
| `VERSION` | 7 | 1 |
| `go.mod` | 5,356 | 114 |
| `go.sum` | 33,254 | 352 |
| `Makefile` | 133 | 13 |
| `build.go` | 12,054 | 464 |
| `doc.go` | 522 | 11 |
| `.golangci.yml` | 3,524 | 99 |
| `SECURITY.md` | 587 | 15 |

### 5.2 仓库格式与公共类型

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `internal/restic/config.go` | 2,169 | 92 |
| `internal/restic/id.go` | 2,198 | 110 |
| `internal/restic/ids.go` | 652 | 40 |
| `internal/restic/idset.go` | 1,742 | 94 |
| `internal/restic/blob.go` | 2,515 | 122 |
| `internal/restic/filetype.go` | 1,220 | 57 |
| `internal/restic/json.go` | 898 | 32 |
| `internal/restic/repository.go` | 6,298 | 167 |

### 5.3 加密、密钥派生与仓库密钥文件

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `internal/repository/crypto/crypto.go` | 7,960 | 328 |
| `internal/repository/crypto/kdf.go` | 2,657 | 102 |
| `internal/repository/crypto/buffer.go` | 573 | 19 |
| `internal/repository/key.go` | 7,828 | 324 |
| `internal/repository/filetype.go` | 730 | 17 |

### 5.4 pack 文件与索引对象层

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `internal/repository/pack/pack.go` | 12,644 | 458 |
| `internal/repository/pack/blob.go` | 842 | 36 |
| `internal/repository/pack/packedblob.go` | 731 | 25 |
| `internal/repository/index/index.go` | 15,198 | 589 |
| `internal/repository/index/master_index.go` | 18,511 | 722 |
| `internal/repository/index/indexmap.go` | 8,929 | 341 |
| `internal/repository/index/associated_data.go` | 4,292 | 198 |

### 5.5 repository 核心流程与锁

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `internal/repository/repository.go` | 39,320 | 1,355 |
| `internal/repository/raw.go` | 1,653 | 56 |
| `internal/repository/packer_manager.go` | 7,337 | 278 |
| `internal/repository/repack.go` | 3,868 | 156 |
| `internal/repository/prune.go` | 23,905 | 711 |
| `internal/repository/lock.go` | 8,806 | 303 |
| `internal/repository/lock_file.go` | 11,508 | 421 |
| `internal/repository/checker.go` | 14,193 | 532 |
| `internal/repository/repair_index.go` | 3,419 | 122 |
| `internal/repository/chunker.go` | 920 | 47 |

### 5.6 backend 抽象、布局、缓存与重试

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `internal/backend/backend.go` | 4,486 | 143 |
| `internal/backend/file.go` | 1,430 | 81 |
| `internal/backend/http_transport.go` | 4,437 | 156 |
| `internal/backend/layout/layout.go` | 299 | 14 |
| `internal/backend/layout/layout_default.go` | 2,271 | 92 |
| `internal/backend/layout/layout_rest.go` | 1,369 | 62 |
| `internal/backend/local/local.go` | 9,326 | 371 |
| `internal/backend/retry/backend_retry.go` | 9,554 | 307 |
| `internal/backend/sema/backend.go` | 3,350 | 130 |
| `internal/backend/cache/backend.go` | 6,677 | 262 |
| `internal/backend/cache/cache.go` | 5,539 | 246 |

### 5.7 归档器与恢复器

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `internal/archiver/archiver.go` | 29,202 | 990 |
| `internal/archiver/file_saver.go` | 7,486 | 333 |
| `internal/archiver/tree_saver.go` | 4,360 | 198 |
| `internal/archiver/tree.go` | 7,237 | 313 |
| `internal/archiver/scanner.go` | 3,569 | 145 |
| `internal/archiver/exclude.go` | 9,705 | 336 |
| `internal/restorer/restorer.go` | 23,689 | 808 |
| `internal/restorer/filerestorer.go` | 11,507 | 405 |
| `internal/restorer/fileswriter.go` | 6,781 | 265 |
| `internal/restorer/sparsewrite.go` | 740 | 34 |

### 5.8 快照数据、校验、遍历与文件系统

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `internal/data/tree.go` | 10,150 | 436 |
| `internal/data/node.go` | 15,821 | 491 |
| `internal/data/snapshot.go` | 7,021 | 258 |
| `internal/data/snapshot_policy.go` | 8,845 | 310 |
| `internal/checker/checker.go` | 9,189 | 327 |
| `internal/walker/walker.go` | 2,985 | 109 |
| `internal/fs/fs_local.go` | 4,910 | 187 |
| `internal/fs/node.go` | 9,280 | 370 |
| `internal/fuse/root.go` | 1,716 | 78 |
| `internal/ui/backup/json.go` | 8,361 | 268 |
| `internal/global/global.go` | 21,381 | 629 |

### 5.9 命令入口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `cmd/restic/main.go` | 6,540 | 244 |
| `cmd/restic/cmd_init.go` | 4,225 | 137 |
| `cmd/restic/cmd_backup.go` | 21,990 | 718 |
| `cmd/restic/cmd_restore.go` | 9,597 | 317 |
| `cmd/restic/cmd_check.go` | 18,136 | 582 |
| `cmd/restic/cmd_unlock.go` | 1,803 | 71 |
| `cmd/restic/cmd_key.go` | 589 | 27 |
| `cmd/restic/cmd_key_add.go` | 4,525 | 143 |
| `cmd/restic/cmd_key_list.go` | 3,048 | 113 |
| `cmd/restic/cmd_prune.go` | 10,841 | 314 |

### 5.10 设计与手册文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `doc/design.rst` | 36,848 | 837 |
| `doc/030_preparing_a_new_repo.rst` | 34,284 | 833 |
| `doc/040_backup.rst` | 34,830 | 826 |
| `doc/050_restore.rst` | 14,214 | 309 |
| `doc/070_encryption.rst` | 1,940 | 53 |
| `doc/077_troubleshooting.rst` | 10,213 | 252 |
| `doc/075_scripting.rst` | 65,029 | 1,050 |
| `doc/047_tuning_parameters.rst` | 7,188 | 145 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,721 字节；自身 SHA-256 为 `92960d5d711be5b890dc67451bfabb65e65f5a14f7937f74d3da15280e7f5fe1`
- 首行：`1051795a62fd89217fe7dc497905c74016036989bc1d543b7204c23a7ae1fc52  restic-v0.20.0/.golangci.yml`
- 末行：`1d85fd728c4d9eb86b9c979df00146a8a6691a9504ee18bb9ef5dc3a7c1e8b9e  restic-v0.20.0/internal/walker/walker.go`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `internal/backend/retry/backend_retry.go`：第 139 行
- `internal/fuse/root.go`：第 41 行
- `internal/repository/lock.go`：第 173 行
- `internal/restorer/fileswriter.go`：第 20 行
- `internal/restorer/restorer.go`：第 343、545 行

以上 5 个文件共 6 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[restic加密备份与仓库恢复边界](../../../../参考资料/来源说明/红队与对抗/restic加密备份与仓库恢复边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [restic-v0.20.0/](restic-v0.20.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
