# containerd 镜像解包与运行时边界 上游原文说明（v2.4.4，固定提交归档）

本页记录 containerd 镜像解包与运行时边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `containerd-v2.4.4` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/containerd/containerd>
- 固定标签：`v2.4.4`（该标签是 annotated tag，标签对象 `81fdcd89579d661beeee858537640b4d3dcde414`，tagger 为 `Samuel Karp <samuelkarp@google.com>`，标签消息首行为 `containerd 2.4.4`，含 PGP 签名块（仅登记存在，签名未验证）。）
- 解引用提交：`575b6ec1f834632945ce544c157809932e75af95`
- 提交树：`675e8774236ea56d80780ea5b8173a3be9ca8a04`；父提交：`801588ba33294d26b5cf97d7fafb85050e0701dd`、`b2b9a3603aac731958405b24076839278845d6da`
- 作者与提交者：作者 `Samuel Karp <me@samuelkarp.com>`（2026-12-22T13:17:54-08:00，UTC 2026-12-22T21:17:54Z）；提交者 `GitHub <noreply@github.com>`（2026-12-22T13:17:54-08:00，UTC 2026-12-22T21:17:54Z）
- 提交主题：`Merge pull request #14846 from samuelkarp/prepare-release-2.4.4`；正文：`Prepare release notes for v2.4.4`；commit 对象含 `gpgsig` 签名块（未验证）
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：根目录 version/version.go 中 Version 常量与 RELEASES.md 发布说明共同声明 2.4.4 版本线；version/version.go 的 Package 为 github.com/containerd/containerd/v2。
- 归档体量：90 个文件、1,046,058 字节、31,714 行；单文件最大 `pkg/oci/spec_opts.go`（55,966 字节、1,906 行）

## 二、许可与项目声明

- `LICENSE`（10,765 字节、191 行）
- `NOTICE`（519 字节、16 行）
- 根目录 LICENSE 为 Apache License 2.0 全文（10,765 字节、191 行），NOTICE 为项目版权与商标声明（519 字节、16 行）；归档同时保留二者原文字节。
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **6,717** 个条目（blob 6,717 个，gitlink 0 个，符号链接 3 个）；blob 总字节 **58,601,025**，合法 UTF-8 文本按 `splitlines()` 计 **1,781,036** 行
- 全树属性：空文件 12 个；含 CR 11 个；非合法 UTF-8 12 个；非空且无末尾换行 74 个（含非 UTF-8 原始字节）；含 BOM 0 个；大小不低于 5,000,000 字节 0 个；路径含禁用字面量 0 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **6,693** 个；本专题归档 **90** 个，未选合规候选 **6,603** 个；未选条目合计 **6,627** 个（含 24 个非合规条目）
- 归档体量：90 个文件、1,046,058 字节、31,714 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 635 个、1,303 行；归档内含禁用字面量的文件 28 个、69 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本、许可与构建元数据 | 7 | 94,312 | 1,820 |
| 2. 设计、安全与验证文档 | 9 | 160,627 | 2,546 |
| 3. 镜像传输、转换与导入导出 | 8 | 76,038 | 2,545 |
| 4. 内容寻址存储与元数据库 | 9 | 154,021 | 5,749 |
| 5. 解包、差异应用与 tar 落地 | 12 | 101,008 | 3,557 |
| 6. 快照器与只读镜像层 | 9 | 133,414 | 4,156 |
| 7. 挂载、环回设备与根文件系统 | 9 | 76,833 | 2,733 |
| 8. 运行时 v2、shim 与任务管理 | 14 | 146,618 | 5,069 |
| 9. 沙箱、OCI 规格与隔离机制 | 13 | 103,187 | 3,539 |
| 合计 | 90 | 1,046,058 | 31,714 |

## 五、90 个归档文件清单

### 5.1 版本、许可与构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `LICENSE` | 10,765 | 191 |
| `NOTICE` | 519 | 16 |
| `README.md` | 11,569 | 199 |
| `RELEASES.md` | 45,295 | 698 |
| `Makefile` | 17,690 | 512 |
| `go.mod` | 7,118 | 163 |
| `version/version.go` | 1,356 | 41 |

### 5.2 设计、安全与验证文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `docs/content-flow.md` | 30,566 | 482 |
| `docs/runtime-v2.md` | 26,443 | 588 |
| `docs/security/THREAT_MODEL.md` | 55,269 | 503 |
| `docs/security/OPERATOR_GUIDELINES.md` | 8,804 | 64 |
| `docs/user-namespaces/README.md` | 8,539 | 202 |
| `docs/snapshotters/erofs.md` | 17,753 | 426 |
| `docs/historical/design/snapshots.md` | 9,048 | 198 |
| `docs/historical/design/mounts.md` | 1,518 | 32 |
| `docs/image-verification.md` | 2,687 | 51 |

### 5.3 镜像传输、转换与导入导出

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `core/transfer/local/pull.go` | 10,407 | 332 |
| `core/transfer/local/import.go` | 4,250 | 166 |
| `core/transfer/local/export.go` | 1,519 | 64 |
| `core/transfer/image/imagestore.go` | 15,087 | 500 |
| `core/transfer/registry/registry.go` | 12,991 | 495 |
| `core/images/image.go` | 14,816 | 440 |
| `core/images/handlers.go` | 13,058 | 426 |
| `core/images/converter/uncompress/uncompress.go` | 3,910 | 122 |

### 5.4 内容寻址存储与元数据库

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `core/content/content.go` | 6,905 | 217 |
| `core/content/helpers.go` | 11,035 | 395 |
| `plugins/content/local/store.go` | 19,290 | 727 |
| `plugins/content/local/writer.go` | 7,238 | 247 |
| `core/metadata/content.go` | 23,597 | 961 |
| `core/metadata/images.go` | 12,023 | 467 |
| `core/metadata/snapshot.go` | 25,232 | 1,008 |
| `core/metadata/db.go` | 14,831 | 569 |
| `core/metadata/gc.go` | 33,870 | 1,158 |

### 5.5 解包、差异应用与 tar 落地

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `core/unpack/unpacker.go` | 27,642 | 960 |
| `core/diff/apply/apply.go` | 5,512 | 210 |
| `core/diff/apply/apply_linux.go` | 2,692 | 105 |
| `core/diff/diff.go` | 5,494 | 162 |
| `core/diff/stream_unix.go` | 3,412 | 164 |
| `pkg/rootfs/apply.go` | 6,507 | 186 |
| `pkg/rootfs/diff.go` | 2,213 | 67 |
| `pkg/archive/tar.go` | 22,946 | 830 |
| `pkg/archive/tar_opts.go` | 3,696 | 111 |
| `pkg/archive/tar_unix.go` | 6,389 | 214 |
| `pkg/archive/compression/compression.go` | 7,645 | 333 |
| `plugins/diff/walking/differ.go` | 6,860 | 215 |

### 5.6 快照器与只读镜像层

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `core/snapshots/snapshotter.go` | 16,315 | 429 |
| `core/snapshots/storage/metastore.go` | 5,687 | 175 |
| `plugins/snapshots/overlay/overlay.go` | 18,343 | 639 |
| `plugins/snapshots/overlay/overlayutils/check.go` | 12,815 | 369 |
| `plugins/snapshots/native/native.go` | 8,493 | 316 |
| `plugins/snapshots/blockfile/blockfile.go` | 13,520 | 482 |
| `plugins/snapshots/erofs/erofs.go` | 42,170 | 1,257 |
| `plugins/diff/erofs/differ.go` | 8,716 | 298 |
| `plugins/snapshots/erofs/blobsource.go` | 7,355 | 191 |

### 5.7 挂载、环回设备与根文件系统

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `core/mount/mount.go` | 6,685 | 218 |
| `core/mount/mount_linux.go` | 17,485 | 590 |
| `core/mount/losetup_linux.go` | 6,668 | 247 |
| `core/mount/loopback_handler_linux.go` | 2,550 | 104 |
| `core/mount/mount_idmapped_linux.go` | 3,711 | 125 |
| `core/mount/manager.go` | 6,269 | 159 |
| `core/mount/manager/manager.go` | 29,525 | 1,160 |
| `pkg/os/os.go` | 2,753 | 93 |
| `pkg/os/mount_linux.go` | 1,187 | 37 |

### 5.8 运行时 v2、shim 与任务管理

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `core/runtime/runtime.go` | 2,538 | 83 |
| `core/runtime/task.go` | 4,319 | 143 |
| `core/runtime/v2/bundle.go` | 5,117 | 184 |
| `core/runtime/v2/bundle_linux.go` | 2,096 | 74 |
| `core/runtime/v2/binary.go` | 7,068 | 236 |
| `core/runtime/v2/command.go` | 4,648 | 159 |
| `core/runtime/v2/shim.go` | 29,431 | 982 |
| `core/runtime/v2/shim_load.go` | 10,177 | 322 |
| `core/runtime/v2/shim_manager.go` | 16,976 | 524 |
| `core/runtime/v2/task_manager.go` | 14,414 | 461 |
| `pkg/shim/shim.go` | 14,803 | 539 |
| `pkg/shim/util_unix.go` | 8,858 | 314 |
| `cmd/containerd-shim-runc-v2/runc/container.go` | 12,632 | 503 |
| `cmd/containerd-shim-runc-v2/process/init.go` | 13,541 | 545 |

### 5.9 沙箱、OCI 规格与隔离机制

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `core/sandbox/controller.go` | 4,638 | 144 |
| `core/sandbox/bridge.go` | 2,991 | 85 |
| `pkg/oci/spec.go` | 8,023 | 334 |
| `pkg/oci/spec_opts.go` | 55,966 | 1,906 |
| `pkg/oci/spec_opts_linux.go` | 2,778 | 80 |
| `pkg/oci/mounts.go` | 1,983 | 73 |
| `pkg/seccomp/seccomp_linux.go` | 2,599 | 80 |
| `pkg/apparmor/apparmor_linux.go` | 1,527 | 45 |
| `pkg/cap/cap_linux.go` | 4,814 | 187 |
| `pkg/namespaces/context.go` | 2,398 | 78 |
| `pkg/sys/unshare_linux.go` | 7,052 | 236 |
| `pkg/imageverifier/image_verifier.go` | 883 | 32 |
| `pkg/imageverifier/bindir/bindir.go` | 7,535 | 259 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,964 字节；自身 SHA-256 为 `80fa73e23a686606eccaeb0cab535d245f91a64897a3d10b9e6d175ad75ad028`
- 首行：`4bbe3b885e8cd1907ab4cf9a41e862e74e24b5422297a4f2fe524e6a30ada2b4  containerd-v2.4.4/LICENSE`
- 末行：`27a516d16769c2c6b7a87237a91e2ac1e87448875b9f3c937003b8770f85ef4e  containerd-v2.4.4/version/version.go`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `core/content/helpers.go`：第 166 行
- `core/images/image.go`：第 99、149、313、348 行
- `core/metadata/content.go`：第 162、265、380 行
- `core/metadata/gc.go`：第 330 行
- `core/metadata/images.go`：第 404 行
- `core/metadata/snapshot.go`：第 929 行
- `core/mount/loopback_handler_linux.go`：第 43、44 行
- `core/mount/losetup_linux.go`：第 48 行
- `core/mount/manager/manager.go`：第 272、382、431、537、550、551、552、564、715、722、742、744、931、984、998、1151 行
- `core/runtime/v2/command.go`：第 39、77、107、119 行
- `core/runtime/v2/shim.go`：第 681 行
- `core/runtime/v2/shim_load.go`：第 171 行
- `core/runtime/v2/task_manager.go`：第 332 行
- `core/snapshots/snapshotter.go`：第 156 行
- `core/transfer/image/imagestore.go`：第 42、43 行
- `core/transfer/local/import.go`：第 121 行
- `core/transfer/local/pull.go`：第 95、251 行
- `core/transfer/registry/registry.go`：第 44、132 行
- `core/unpack/unpacker.go`：第 422、668、942 行
- `pkg/archive/tar.go`：第 681 行
- `pkg/oci/spec_opts.go`：第 964 行
- `pkg/shim/shim.go`：第 379 行
- `pkg/shim/util_unix.go`：第 71 行
- `pkg/sys/unshare_linux.go`：第 85 行
- `plugins/content/local/store.go`：第 265、341、482、518、534 行
- `plugins/snapshots/blockfile/blockfile.go`：第 60、244、463 行
- `plugins/snapshots/erofs/erofs.go`：第 220、539、636、704、906、1027、1236 行
- `plugins/snapshots/overlay/overlay.go`：第 260 行

以上 28 个文件共 69 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[containerd镜像解包与运行时边界](../../../../参考资料/来源说明/红队与对抗/containerd镜像解包与运行时边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [containerd-v2.4.4/](containerd-v2.4.4/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
