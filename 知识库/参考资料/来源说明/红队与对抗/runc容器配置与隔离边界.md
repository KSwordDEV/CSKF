# runc 容器配置与隔离边界（runc v1.6.1，固定提交归档）

本说明对应专题 [runc 容器配置与隔离边界](../../../云与容器/容器与云原生/runc容器配置与隔离边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-23。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未启动、未执行、未实测 runc、Go、CRIU、libseccomp、libpathrs、systemd、容器引擎、任何依赖库、测试任务或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/opencontainers/runc>（标签 `v1.6.1`） | runc 贡献者（标签与提交作者/提交者均为 `Kir Kolyshkin <kolyshkin@gmail.com>`；标签消息致谢 Aleksa Sarai 与 Kir Kolyshkin） | annotated 标签对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，标签者 `Kir Kolyshkin <kolyshkin@gmail.com>`，标签时间戳 `1797570123 -0800`（`2026-12-18T13:02:03+00:00`），标签消息 `runc v1.6.1 -- "I took the wrong road that led to the wrong tendencies."` 并附 PGP 签名（未验证）；解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交树 `8dd8770832d1ac9f8ba7de06d607d4767e9b40ae`，父提交 `77afd60111f6b9071a32d57c04673776facbd615`，作者与提交者均为 `Kir Kolyshkin <kolyshkin@gmail.com>`、作者时间 `1797565611 -0800`（`2026-12-18T11:46:51+00:00`）、提交时间 `1797569400 -0800`（`2026-12-18T12:50:00+00:00`），提交主题 `VERSION: release v1.6.1`，提交正文 `Signed-off-by: Kir Kolyshkin <kolyshkin@gmail.com>` | `LICENSE`（191 行、10,758 字节）为 Apache License 2.0 全文；`NOTICE`（17 行、515 字节、无末尾换行）包含 `Copyright 2012-2015 Docker, Inc.`、项目开发声明与出口管制提示；所选源码、文档、构建、许可文本与测试以外文件未改动任何字符 | [上游原文/runc-v1.6.1](../../../云与容器/容器与云原生/runc容器配置与隔离边界/上游原文/README.md)（说明页；文件位于专题 `上游原文/runc-v1.6.1/`） | 共 90 个内容文件、1,006,132 字节、30,347 行：根目录、许可与项目文档 14 个（214,017 字节、4,648 行）；CLI 与生命周期入口 12 个（60,659 字节、2,063 行）；OCI 配置、校验与 specconv 15 个（147,298 字节、4,385 行）；user namespace 与 capabilities 6 个（35,454 字节、1,389 行）；rootfs、挂载、pathrs 与 exeseal 12 个（108,560 字节、3,149 行）；init、运行时、nsenter、console、sync 与 checkpoint 15 个（224,440 字节、7,289 行）；LSM 与 seccomp 8 个（148,490 字节、5,163 行）；cgroups v1/v2（vendor `opencontainers/cgroups v0.1.2`）8 个（67,214 字节、2,261 行）。逐文件路径、字节、行数、禁用行与 SHA-256 见 [上游原文/README.md](../../../云与容器/容器与云原生/runc容器配置与隔离边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../云与容器/容器与云原生/runc容器配置与隔离边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：保留“项目文档与威胁模型 → OCI 配置结构、校验与 specconv → CLI 与生命周期入口 → 命名空间、用户映射、能力与 capabilities → LSM 与 seccomp → rootfs、挂载、pathrs 与 exeseal → init、运行时、同步、控制台、网络与 checkpoint → cgroup v1/v2 与 systemd 驱动 → 许可与构建元数据”这条主链，并完整保留许可与声明。runc 1.6.z 的 cgroup 实现已经迁移到 vendor 中的独立模块 `github.com/opencontainers/cgroups v0.1.2`，因此专题归档其 8 个文件（`cgroups.go`、`config_linux.go`、`manager/new.go`、`fs/fs.go`、`fs2/fs2.go`、`fs2/memory.go`、`devices/ebpf_linux.go`、`systemd/v2.go`）；另外归档 `vendor/github.com/opencontainers/runtime-spec` 2 个、`vendor/github.com/opencontainers/selinux` 2 个、`vendor/github.com/moby/sys/capability` 2 个、`vendor/github.com/seccomp/libseccomp-golang` 2 个，用于核对 OCI 结构、SELinux 标签、能力与 seccomp 的调用边界。未复制整仓、未检出 Git 历史与其它分支、未归档测试与绝大部分传递依赖。
- 原文按仓库相对路径原样存放于专题 `上游原文/runc-v1.6.1/`，字节未做任何修改；全部文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换，并逐文件以 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 比对一致。90 个文件全部为合法 UTF-8、无 CR、非空、严格小于 5 MB、LF 换行且有末尾换行；无末尾换行的 6 个路径均未选入归档，已在本说明第五部分与上游原文说明中列出。归档原文有 15 个文件共 34 行包含项目约定禁用字面量，这些行保持原样并在本说明第三部分与上游原文说明中逐文件逐行登记。自写文档均为 UTF-8 无 BOM、LF、末尾换行，不写禁用原词；节选代码块逐行等于归档闭区间且避开禁用行。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、专题 README、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`v1.6.1` 是上游发布的带独立对象的 annotated tag，标签消息明确说明它是 1.6.z 的第一个补丁版本，修复 high-severity 问题 CVE-2026-151720（`tmpcopyup` 沿符号链接复制内容，导致与被启动容器共享可写卷的容器可让 runc 读写宿主文件），把静态发布二进制更新到 libseccomp 2.6.2（#5655、#5656）、更新 libpathrs 到 0.2.7（#5644），并说明 `tmpcopyup` 不再跟随路径、复制深度受打开文件数限制（每层约 2 个 fd，1024 限制下约 500 层）、并发修改导致的重复目录项报错、FIFO 与 socket 可复制。版本声明与归档文本对应：`VERSION` 一行 `1.6.1`；`go.mod` 固定 `runtime-spec v1.3.0`、`opencontainers/cgroups v0.1.2`、`cyphar.com/go-pathrs v0.2.7`、`selinux v1.15.1`、`libseccomp-golang v0.12.0`、`go-criu/v8 v8.5.0` 等；`CHANGELOG.md` 首段为 `[1.6.1] - 2026-12-17`；`docs/spec-conformance.md` L3 声明实现 OCI Runtime Spec v1.3.0 的 Linux 平台并列出两处偏差（不校验 `ociVersion`；未配置 umask 时 init 默认 `0022`，exec 保留调用方 umask）。固定该提交后，专题中所有行号与机制描述均以其为准。归档保留 `Makefile`、`go.mod`、`LICENSE`、`NOTICE` 等构建与许可元数据，但未安装或执行任何构建工具、编译器或运行时。
- 仓库规模说明：固定提交下对象树共 1,185 个叶子条目（`100644` 1,163 个、`100755` 21 个、`120000` 符号链接 1 个，0 个 gitlink），另有 145 个子目录树对象（加根树共 146 棵），全部叶子 blob 总字节 13,165,867；全树 1 个文件含 CR 且同时是唯一非合法 UTF-8（`docs/Security-Audit.pdf`，222,551 字节），0 个空文件，0 个不小于 5 MB，6 个无末尾换行，合规候选 1,184 个；本专题归档 90 个文件，其余 1,095 个路径仅登记未复制。归档中单文件最大为 `CHANGELOG.md`（112,180 字节、2,334 行）。未选的 1,095 个路径按顶层分布为 `vendor` 828 个、`libcontainer` 94 个、`tests` 84 个、根目录 31 个、`man` 19 个、`script` 12 个、`.github` 10 个、`internal` 9 个、`docs` 4 个、`types` 2 个、`.oss-scanner` 1 个、`contrib` 1 个。
- 许可注意：`LICENSE` 与 `NOTICE` 均按原始字节归档；`NOTICE` 无末尾换行已在归档说明与本说明记录；`README.md` L16 说明官方发布由仓库根目录 `runc.keyring` 中密钥签名，该密钥文件未选入归档。本专题只引用许可文本与声明，未对许可文本作法律解释；本库自写 Markdown 按项目约定采用 MIT，归档文件、逐行节选与中文注释的再分发应自行核实 Apache License 2.0 与 `NOTICE` 声明的保留义务。
- 引用入口：[专题 README](../../../云与容器/容器与云原生/runc容器配置与隔离边界/README.md)、[机制与源码拆解](../../../云与容器/容器与云原生/runc容器配置与隔离边界/机制与源码拆解.md)、[检测映射](../../../云与容器/容器与云原生/runc容器配置与隔离边界/检测映射.md)、[拆解注释索引](../../../云与容器/容器与云原生/runc容器配置与隔离边界/拆解注释/README.md)、[上游原文 README](../../../云与容器/容器与云原生/runc容器配置与隔离边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../云与容器/容器与云原生/runc容器配置与隔离边界/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 未选的 1,095 个 runc 仓库路径：`vendor` 828 个（`github.com` 459、`golang.org` 357、`cyphar.com` 11、根文件 `vendor/modules.txt` 1）、`libcontainer` 94 个（根目录文件 22、`configs` 15、`nsenter` 12、`integration` 10、`intelrdt` 10、`system` 7、`seccomp` 5、`apparmor` 2、`capabilities` 2、`exeseal` 2、`internal` 2、`utils` 2、`keys` 1、`logs` 1、`specconv` 1）、`tests` 84 个、根目录 31 个、`man` 19 个、`script` 12 个、`.github` 10 个、`internal` 9 个、`docs` 4 个、`types` 2 个、`.oss-scanner` 1 个、`contrib` 1 个 | 固定提交对象树中除已选 90 个外的其余路径 | 超出本专题主链范围、主要为测试/手册/CI/其它依赖，或按合规筛选被排除（如 `docs/Security-Audit.pdf`） | 未复制全文；路径计数与分布登记在此处及上游原文 README。其中根目录未选的 `utils.go` 含 CLI 辅助 `startContainer` 等实现，专题 CLI 分析仅能引用已归档命令文件中的调用点，不能逐行核对该辅助 |
| `docs/Security-Audit.pdf` | 固定提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21` | 222,551 字节，含 CR 且非合法 UTF-8；Cure53 第三方安全审计报告 PDF | 未归档、未解析正文；仅在 `README.md` L22-L23 与审计提及处登记其存在 |
| Git 标签与提交的 PGP 签名、`runc.keyring` | 标签 `v1.6.1`（tag 对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`） | 归档固定为提交树内文本文件，不含 `.git` 对象库之外的密钥文件；本专题只读取对象库元数据 | 未验证签名；在说明中登记签名存在，不声称密码学验证 |
| 上游运行时依赖的完整源码：`github.com/opencontainers/runtime-spec` v1.3.0（仅归档 `specs-go/config.go` 与 `version.go` 两个文件）、`github.com/opencontainers/cgroups` v0.1.2（仅归档 8 个文件）、`github.com/opencontainers/selinux` v1.15.1（仅归档 `label_linux.go` 与 `selinux_linux.go`）、`github.com/moby/sys/capability` v0.5.0（仅归档 `capability.go` 与 `capability_linux.go`）、`github.com/seccomp/libseccomp-golang` v0.12.0（仅归档 `seccomp.go` 与 `seccomp_internal.go`）、`cyphar.com/go-pathrs` v0.2.7、`github.com/checkpoint-restore/go-criu/v8` v8.5.0、`github.com/containerd/console` v1.0.5、`github.com/cyphar/filepath-securejoin` v0.7.0、`github.com/moby/sys/mountinfo` v0.7.3、`github.com/moby/sys/user` v0.5.1、`github.com/moby/sys/userns` v0.2.1、`github.com/sirupsen/logrus` v1.10.2、`github.com/urfave/cli/v3` v3.14.0、`github.com/vishvananda/netlink` v1.3.1、`github.com/vishvananda/netns` v0.0.5、`golang.org/x/net` v0.63.0、`golang.org/x/sys` v0.50.0 等 | 版本见固定提交的 `go.mod` L5-L29 | 完整依赖树体量远超专题范围；多数依赖仅供编译或与隔离边界关系较远 | 仅在 `go.mod`、`vendor` 已选调用文件与上游原文 README 中登记版本与相关调用，不复制全文；未检查其仓库来源、未构建依赖 |
| 外部规范与说明：OCI Runtime Spec v1.3.0 `config.md` 等原始文档、Linux 手册页（`namespaces(7)`、`seccomp(2)`、`cgroup(7)` 等）、libseccomp/libpathrs/CRIU 项目文档 | 由固定提交注释与链接引用，未另行下载 | 专题只以固定提交归档文本为证据来源，未访问网络或下载外部文档 | 机制主文仅在引用归档代码注释或已归档文档时说明其含义；未将外部文档内容作为已核对来源 |
| `runc` 仓库历史提交、分支、issue 与安全公告正文 | 固定提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21` 之外 | 专题仅固定单个提交与标签对象元数据，不读取其它提交内容；安全公告仅通过 `CHANGELOG.md` 与标签消息登记 | 未复制、未联网核对；CVE 编号、修复摘要与 PR 号均以归档的 `CHANGELOG.md` 与标签消息为准，未独立核验公告正文 |
| 运行环境与生成物：内核镜像、systemd 单元、cgroup 目录、CRIU 镜像、容器 rootfs、测试脚本与构建产物 | 不适用 | 专题为静态阅读，不执行安装/构建/运行 | 全部未创建、未安装、未执行；无运行结果可归档 |

## 三、取得方式与校验

取得方式：在本地已有的只读 Git 仓库副本 `sub_runc` 中，仅使用只读查询命令核对引用与对象类型（`git -C sub_runc rev-parse HEAD`、`git -C sub_runc rev-parse HEAD^{tree}`、`git -C sub_runc cat-file -t refs/tags/v1.6.1`、`git -C sub_runc show-ref`、`git -C sub_runc ls-tree -r`、`git -C sub_runc ls-tree -r -t -d`、`git -C sub_runc cat-file blob HEAD:<路径>`、`git -C sub_runc cat-file -p <tag>` 等）。没有在 `sub_runc` 中执行 checkout、切换分支、修改、写入、打包或任何清理操作；没有联网克隆、下载或访问 GitHub 页面。专题归档与 SHA 清单位于 `repo/知识库/云与容器/容器与云原生/runc容器配置与隔离边界/上游原文/`，自写文档位于专题目录与来源说明目录中。

归档过程：按锁定清单从 `sub_runc` 用 `git cat-file blob HEAD:<路径>` 读取 90 个文件的固定提交对象库原始字节，写入专题 `上游原文/runc-v1.6.1/<相对路径>`，保留相对路径与文件名。逐文件校验：写入字节长度等于对象树 size；对原始字节计算 `sha1("blob " + 十进制长度 + "\0" + 原始字节)` 并与 `ls-tree` 返回的 blob oid 一致；计算 SHA-256 并与清单一致；检查 UTF-8 合法性、无 CR、非空、严格小于 5,000,000 字节；检查每文件行数按 `splitlines()` 口径统计。然后重读 90 个归档文件复核长度与 SHA-256，全部通过。90 个归档文件均为合法 UTF-8、无 CR、非空、严格小于 5 MB、LF 换行且末尾有换行，共 1,006,132 字节、30,347 行；单文件最大为 `CHANGELOG.md`（112,180 字节、2,334 行）。

SHA 清单：`上游原文/SHA256SUMS.txt` 共 90 行、9,901 字节，自身 SHA-256 为 `cea1c1837a6836dadc40e6f5cacdc676144291a2dbbbd7415d9e26f9464ed880`；UTF-8 无 BOM、LF 换行、末尾有换行；每行格式为 64 位小写十六进制 SHA-256 + 两个空格 + `runc-v1.6.1/<相对路径>`；按路径 Unicode 码点排序；仅覆盖 90 个归档文件，不包含 `上游原文/README.md` 与清单自身。首行为 `56ba86b151b479ce18cd8c834186bafc63ea386456ce1822ae5cad47cf350aa0  runc-v1.6.1/CHANGELOG.md`，末行为 `e8d46a12d9ba6c24e2d0eac377c0c5d5af4fd87901b31cc6ad3a2e386794b929  runc-v1.6.1/vendor/github.com/seccomp/libseccomp-golang/seccomp_internal.go`。复验可在专题 `上游原文` 目录使用兼容 `sha256sum -c` 的工具校验，或按路径重新从固定提交读取 blob 并比较长度、SHA-1 与 SHA-256。

固定提交全树有 6 个路径的原始 blob 没有末尾换行，均未选入归档：`libcontainer/nsenter/test/escape.c`（符号链接，模式 `120000`）、`vendor/github.com/aperturerobotics/protobuf-go-lite/.ignore`、`vendor/github.com/aperturerobotics/protobuf-go-lite/LICENSE`、`vendor/github.com/docker/go-units/MAINTAINERS`、`vendor/github.com/urfave/cli/v3/autocomplete/powershell_autocomplete.ps1`、`vendor/github.com/vishvananda/netlink/CHANGELOG.md`。归档的 90 个文件无此情况。

归档原文中有 15 个文件共 34 行包含项目约定禁用字面量；因归档保留原始字节，这些行保持原样。自写文档不写出原词，以下使用类别代号登记：类别 A（大写待办标记）、类别 B（大写修复类标记）、类别 C（注释起始标记）。行号为相对 `上游原文/runc-v1.6.1/` 的 1-based 行号，这些行均未进入任何自写文档正文、注释讲解或节选代码块：

- `CHANGELOG.md`：类别 B（大写修复类标记）L1498；类别 C（注释起始标记）L2246、L2255、L2261、L2280、L2295、L2308、L2319、L2329。
- `Makefile`：类别 A（大写待办标记）L20、L220。
- `docs/cgroup-v2.md`：类别 C（注释起始标记）L7。
- `libcontainer/console_linux.go`：类别 A（大写待办标记）L99。
- `libcontainer/container_linux.go`：类别 A（大写待办标记）L577。
- `libcontainer/criu_linux.go`：类别 A（大写待办标记）L321、L678、L927。
- `libcontainer/exeseal/overlayfs_linux.go`：类别 A（大写待办标记）L49。
- `libcontainer/nsenter/nsexec.c`：类别 A（大写待办标记）L802、L1127。
- `libcontainer/process_linux.go`：类别 A（大写待办标记）L842、L1180、L1181。
- `libcontainer/rootfs_linux.go`：类别 A（大写待办标记）L756、L797、L880。
- `libcontainer/seccomp/patchbpf/enosys_linux.go`：类别 A（大写待办标记）L66、L542；类别 B（大写修复类标记）L310。
- `libcontainer/specconv/spec_linux.go`：类别 B（大写修复类标记）L1090、L1141。
- `libcontainer/utils/utils_unix.go`：类别 A（大写待办标记）L145。
- `vendor/github.com/seccomp/libseccomp-golang/seccomp.go`：类别 A（大写待办标记）L43。
- `vendor/github.com/seccomp/libseccomp-golang/seccomp_internal.go`：类别 A（大写待办标记）L311。

以上总计 15 个文件、34 行；同一份逐文件逐行登记也写入 [上游原文说明](../../../云与容器/容器与云原生/runc容器配置与隔离边界/上游原文/README.md)。

## 四、未执行声明

本专题所有内容来自固定提交源码、文档、许可、构建文本与威胁模型的静态阅读，以及本地归档文件的 SHA-1/SHA-256、字节长度、UTF-8、换行与禁用字面量扫描。未安装、未编译、未构建、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs、systemd、容器引擎、Docker、Podman、CRI-O、编译工具、脚本或任何被分析程序与依赖；未创建或启动任何容器，未执行任何钩子、epoll/seccomp 过滤器、cgroup 写入、命名空间切换、信号发送、检查点恢复、事件订阅、CLI 子命令或测试；未对任何主机、进程、文件系统、网络或服务做探测、隔离实验或实际验证。专题中的机制解释、观测层次、九条行为链 C1～C9、指标、查询方向与隔离验证设计全部基于静态推演，未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则。所有归档与哈希核对只说明本地文件与固定提交对象字节一致，不构成运行验证、漏洞验证或安全评估结论；相关自写文档中出现的路径、行号与状态值均需以归档原文和未来受控环境实测为准。

## 五、已知缺口

第一，归档取舍带来源码缺口：未选 1,095 个路径中包括全部 `tests/` 84 个、`man/` 19 个、`script/` 12 个、`.github/` 10 个、多数 `libcontainer` 未选文件（94 个，含 `libcontainer` 根目录 22 个与 CLI 辅助 `utils.go`、`keys`、`status` 等未选路径）、`docs` 中除本专题入选的 4 个文档之外的其它文档（含审计 PDF）、根目录未选 31 个（含 `utils.go`、`start.go`、`state.go`、`features.go`、`runc.keyring` 等）以及 vendor 828 个其它依赖；因此 CLI 中 `startContainer` 等辅助函数、部分挂载/网络/控制台细节、集成测试断言、旧文档与完整依赖行为无法逐行核对。第二，`docs/Security-Audit.pdf` 因含 CR 且非合法 UTF-8 被排除，未解析 Cure53 审计报告正文；标签与提交的 PGP 签名未做密码学验证，未联网核对 GitHub 页面、安全公告正文或 CVE 详情，所有 CVE 编号、修复摘要与 PR 号仅以归档 `CHANGELOG.md` 与标签消息为准。第三，未进行任何编译、运行、测试或隔离验证，无法确认不同内核版本（旧内核缺少 `TIOCGPTPEER`、时间命名空间、无 cgroup 命名空间、cgroup v1/v2 混用、无私有挂载/用户命名空间）、libseccomp/libpathrs 版本、systemd 版本（cpuset 委派、`OOMPolicy` 支持差异）、LSM 启用状态以及 rootless 组合下的实际行为；静态阅读不能替代运行结果。第四，归档原文中 15 个文件 34 行含禁用字面量（已逐行登记），仅作为历史注释/待办保持原样，不代表当前逻辑；自写文档与节选均避开这些行，但归档原文仍可在直接阅读时看到原词。第五，检测映射中的观测层次、行为链 C1～C9、日志指标、查询与隔离验证设计均为未执行的草稿，未映射到具体产品数据源、未验证字段可用性与误报率、未形成可部署规则；本专题也不提供漏洞利用步骤或绕过方法，仅记录静态机制与后续验证入口。第六，`vendor/github.com/opencontainers/cgroups` 的 8 个文件只是 `opencontainers/cgroups v0.1.2` 的一部分，cgroup v1 systemd 驱动、其它控制器实现与依赖内部辅助未归档，v1/v2 资源限制的完整细节存在未覆盖分支；`opencontainers/runtime-spec` 仅归档 `config.go` 与 `version.go`，规范文档正文未归档，仅能依据 `docs/spec-conformance.md` 与字段注释理解规范约束。
