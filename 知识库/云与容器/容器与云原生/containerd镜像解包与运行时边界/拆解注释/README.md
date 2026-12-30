# 拆解注释索引：containerd 镜像解包与运行时边界

本目录包含五篇逐段拆解注释，围绕 标签 `v2.4.4`（tag tag，解引用提交 `575b6ec1f834632945ce544c157809932e75af95`） 的归档原文做 1-based 闭区间节选与导读。五篇共 82 处节选，覆盖 67 个归档文件，全部节选由构建脚本从 `上游原文/containerd-v2.4.4/` 逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，未运行任何被分析服务或载荷，结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-版本构建与内容元数据注释.md](01-版本构建与内容元数据注释.md) | 16 | 11 | `Makefile` L17-L36（节选 17-36）<br>`core/content/content.go` L28-L106（节选 28-46、89-106）<br>`core/metadata/content.go` L49-L642（节选 49-70、582-642）<br>`core/metadata/db.go` L43-L420（节选 43-56、383-420）<br>`core/metadata/gc.go` L66-L310（节选 66-101、275-310）<br>`core/metadata/images.go` L347-L376（节选 347-376）<br>`docs/content-flow.md` L13-L375（节选 13-28、353-375）<br>`go.mod` L1-L30（节选 1-30）<br>`plugins/content/local/store.go` L63-L76（节选 63-76）<br>`plugins/content/local/writer.go` L79-L136（节选 79-136）<br>`version/version.go` L1-L41（节选 1-41） |
| [02-镜像传输解包与差异应用注释.md](02-镜像传输解包与差异应用注释.md) | 16 | 12 | `core/diff/apply/apply.go` L62-L110（节选 62-110）<br>`core/diff/apply/apply_linux.go` L34-L73（节选 34-73）<br>`core/images/converter/uncompress/uncompress.go` L37-L80（节选 37-80）<br>`core/images/handlers.go` L73-L108（节选 73-108）<br>`core/images/image.go` L35-L135（节选 35-53、103-135）<br>`core/transfer/image/imagestore.go` L100-L140（节选 100-140）<br>`core/transfer/local/export.go` L26-L64（节选 26-64）<br>`core/transfer/local/import.go` L36-L90（节选 36-90）<br>`core/transfer/local/pull.go` L39-L93（节选 39-93）<br>`core/transfer/registry/registry.go` L368-L430（节选 368-430）<br>`core/unpack/unpacker.go` L210-L854（节选 210-234、490-535、670-687、805-854）<br>`pkg/rootfs/apply.go` L57-L111（节选 57-111） |
| [03-tar快照器与只读层注释.md](03-tar快照器与只读层注释.md) | 16 | 14 | `core/snapshots/snapshotter.go` L37-L77（节选 37-77）<br>`core/snapshots/storage/metastore.go` L36-L99（节选 36-99）<br>`pkg/archive/compression/compression.go` L135-L172（节选 135-172）<br>`pkg/archive/tar.go` L163-L400（节选 163-235、343-400）<br>`pkg/archive/tar_opts.go` L51-L86（节选 51-86）<br>`pkg/archive/tar_unix.go` L114-L151（节选 114-151）<br>`plugins/diff/erofs/differ.go` L105-L160（节选 105-160）<br>`plugins/diff/walking/differ.go` L60-L125（节选 60-125）<br>`plugins/snapshots/blockfile/blockfile.go` L137-L269（节选 137-165、245-269）<br>`plugins/snapshots/erofs/blobsource.go` L37-L100（节选 37-100）<br>`plugins/snapshots/erofs/erofs.go` L165-L215（节选 165-215）<br>`plugins/snapshots/native/native.go` L214-L280（节选 214-280）<br>`plugins/snapshots/overlay/overlay.go` L121-L176（节选 121-176）<br>`plugins/snapshots/overlay/overlayutils/check.go` L178-L230（节选 178-230） |
| [04-挂载环回与runtimeshim注释.md](04-挂载环回与runtimeshim注释.md) | 16 | 14 | `cmd/containerd-shim-runc-v2/process/init.go` L121-L190（节选 121-190）<br>`core/mount/loopback_handler_linux.go` L46-L66（节选 46-66）<br>`core/mount/losetup_linux.go` L67-L115（节选 67-115）<br>`core/mount/manager/manager.go` L132-L160（节选 132-160）<br>`core/mount/mount.go` L35-L53（节选 35-53）<br>`core/mount/mount_idmapped_linux.go` L29-L63（节选 29-63）<br>`core/mount/mount_linux.go` L43-L368（节选 43-74、337-368）<br>`core/runtime/v2/binary.go` L66-L120（节选 66-120）<br>`core/runtime/v2/bundle.go` L50-L132（节选 50-105、105-132）<br>`core/runtime/v2/shim.go` L80-L145（节选 80-145）<br>`core/runtime/v2/shim_load.go` L39-L95（节选 39-95）<br>`core/runtime/v2/task_manager.go` L56-L102（节选 56-102）<br>`pkg/shim/shim.go` L124-L162（节选 124-162）<br>`pkg/shim/util_unix.go` L245-L290（节选 245-290） |
| [05-沙箱OCI与隔离验证注释.md](05-沙箱OCI与隔离验证注释.md) | 18 | 16 | `core/sandbox/bridge.go` L30-L85（节选 30-85）<br>`core/sandbox/controller.go` L30-L78（节选 30-78）<br>`docs/image-verification.md` L41-L51（节选 41-51）<br>`docs/security/OPERATOR_GUIDELINES.md` L18-L39（节选 18-39）<br>`docs/user-namespaces/README.md` L104-L140（节选 104-140）<br>`pkg/apparmor/apparmor_linux.go` L29-L45（节选 29-45）<br>`pkg/cap/cap_linux.go` L32-L110（节选 32-58、78-110）<br>`pkg/imageverifier/bindir/bindir.go` L38-L111（节选 38-111）<br>`pkg/imageverifier/image_verifier.go` L25-L32（节选 25-32）<br>`pkg/namespaces/context.go` L29-L43（节选 29-43）<br>`pkg/oci/mounts.go` L25-L70（节选 25-70）<br>`pkg/oci/spec.go` L73-L118（节选 73-118）<br>`pkg/oci/spec_opts.go` L500-L569（节选 500-513、550-569）<br>`pkg/oci/spec_opts_linux.go` L27-L77（节选 27-77）<br>`pkg/seccomp/seccomp_linux.go` L46-L78（节选 46-78）<br>`pkg/sys/unshare_linux.go` L33-L84（节选 33-84） |
| 合计 | 82 | 67 | 五篇合计覆盖 67 个不同归档文件 |

上表“覆盖文件与行号范围”先给出该文件在本篇涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中重复出现时按篇目分别统计，合计行是去重后的归档文件数。所有行号均相对于归档根目录 `上游原文/containerd-v2.4.4/`，不是相对于专题目录。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01-版本构建与内容元数据注释.md](01-版本构建与内容元数据注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [02-镜像传输解包与差异应用注释.md](02-镜像传输解包与差异应用注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [03-tar快照器与只读层注释.md](03-tar快照器与只读层注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [04-挂载环回与runtimeshim注释.md](04-挂载环回与runtimeshim注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [05-沙箱OCI与隔离验证注释.md](05-沙箱OCI与隔离验证注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口；[检测映射.md](../检测映射.md) 把注释中的机制链路整理为 C1～C9 观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行号、字节与内容保持原样；若节选原文包含反引号围栏，外层围栏会自动加长。归档中原本含禁用字面量的行均已登记在 [上游原文说明](../上游原文/README.md) 第七节，五篇节选区间均由构建脚本校验避开。

## 复验方法

1. 核对归档完整性：按 `上游原文/SHA256SUMS.txt` 对 90 个归档路径计算 SHA-256；清单自身哈希与首末行见 [上游原文说明](../上游原文/README.md) 第六节。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/containerd-v2.4.4/` 读取 1-based 闭区间，逐行与代码块比较。
3. 核对节选数量与索引：五篇导语分别声明各自节选数，应能数出对应数量的“原文件”标记行，并与本页表格的节选数、覆盖文件数和合计一致。
4. 核对格式约束：自写 Markdown 为 UTF-8 无 BOM、LF、末尾有换行，不含零宽字符；正文含“静态阅读”“未安装”“未执行”“未实测”声明词。
5. 核对范围边界：本目录不包含可执行程序、构建脚本、测试或数据载荷；所有机制判断均为静态阅读，未执行、未实测。

- 归档清单 `上游原文/SHA256SUMS.txt` 共 90 行、9,964 字节，自身 SHA-256 为 `80fa73e23a686606eccaeb0cab535d245f91a64897a3d10b9e6d175ad75ad028`，首行为 `4bbe3b885e8cd1907ab4cf9a41e862e74e24b5422297a4f2fe524e6a30ada2b4  containerd-v2.4.4/LICENSE`，末行为 `27a516d16769c2c6b7a87237a91e2ac1e87448875b9f3c937003b8770f85ef4e  containerd-v2.4.4/version/version.go`；可在 `上游原文/` 目录下用 `sha256sum -c` 或等价工具复验。

<!-- kb-navigation:start -->

- [01-版本构建与内容元数据注释.md](01-版本构建与内容元数据注释.md)
- [02-镜像传输解包与差异应用注释.md](02-镜像传输解包与差异应用注释.md)
- [03-tar快照器与只读层注释.md](03-tar快照器与只读层注释.md)
- [04-挂载环回与runtimeshim注释.md](04-挂载环回与runtimeshim注释.md)
- [05-沙箱OCI与隔离验证注释.md](05-沙箱OCI与隔离验证注释.md)

<!-- kb-navigation:end -->
