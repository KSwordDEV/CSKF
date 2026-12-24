# 上游原文说明：runc 1.6.1

本目录保存从 `opencontainers/runc` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs、systemd、容器引擎或任何依赖，未创建容器、执行钩子、运行过滤器、写入 cgroup、触发检查点恢复或运行测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/opencontainers/runc>
- 标签：`v1.6.1`（annotated tag，`git cat-file -t refs/tags/v1.6.1` 返回 `tag`）
- 标签对象：`7de8a318ee65923cba40fbf48a0f224ddac77348`
- 标签者：`Kir Kolyshkin <kolyshkin@gmail.com>`
- 标签时间：时间戳 `1797570123 -0800`（`2026-12-18T13:02:03+00:00`）
- 标签消息：`runc v1.6.1 -- "I took the wrong road that led to the wrong tendencies."`；正文说明这是 1.6.z 系列首个补丁版本，修复 high-severity 问题 CVE-2026-151720（`tmpcopyup` 过去沿符号链接复制挂载点内容，可能使与被启动容器共享可写卷的容器让 runc 读写宿主文件），更新静态发布二进制中的 libseccomp 到 2.6.2（#5655、#5656），更新 libpathrs 到 0.2.7（#5644），并说明 `tmpcopyup` 不再跟随路径、复制深度受打开文件数限制（每层约 2 个 fd，1024 限制下约 500 层）、并发修改导致的重复目录项现在报错、FIFO 与 socket 现在可被复制；标签致谢 Aleksa Sarai 与 Kir Kolyshkin，附有 PGP 签名（本专题仅登记签名存在，未做密码学验证）
- 解引用提交：`37b7bd4ed6b544b5fe01ef2787252aff23531f21`
- 提交树：`8dd8770832d1ac9f8ba7de06d607d4767e9b40ae`；父提交：`77afd60111f6b9071a32d57c04673776facbd615`
- 提交作者与作者时间：`Kir Kolyshkin <kolyshkin@gmail.com>`，`1797565611 -0800`（`2026-12-18T11:46:51+00:00`）
- 提交者与提交时间：`Kir Kolyshkin <kolyshkin@gmail.com>`，`1797569400 -0800`（`2026-12-18T12:50:00+00:00`）
- 提交主题：`VERSION: release v1.6.1`；提交正文：`Signed-off-by: Kir Kolyshkin <kolyshkin@gmail.com>`
- 取得与归档日期：2026-12-23
- 版本声明：`VERSION` 仅一行 `1.6.1`（含末尾换行）；`go.mod` L1-L29 声明模块 `github.com/opencontainers/runc`、Go 版本 1.26.0，并固定 `cyphar.com/go-pathrs v0.2.7`、`github.com/opencontainers/runtime-spec v1.3.0`、`github.com/opencontainers/cgroups v0.1.2`、`github.com/opencontainers/selinux v1.15.1`、`github.com/seccomp/libseccomp-golang v0.12.0`、`github.com/checkpoint-restore/go-criu/v8 v8.5.0` 等依赖；`CHANGELOG.md` 首段标题为 `[1.6.1] - 2026-12-17`；`Makefile` L27-L28 通过 `-X main.gitCommit=` 与可选 `-X main.extraVersion=` 注入版本信息；`README.md` L61-L64 声明启用 `libpathrs` 构建标签时至少需要 libpathrs 0.2.5，CI 安装脚本使用 0.2.7；`CHANGELOG.md` L40-L78 同时记录 v1.6.0 对 CVE-2026-135844 的修复（`moby/sys/user v0.5.1`）
- 许可：`LICENSE`（191 行、10,758 字节，首行为空行）为 Apache License 2.0 全文；`NOTICE`（17 行、515 字节，含末尾换行）包含 `Copyright 2012-2015 Docker, Inc.`、项目开发声明与出口管制提示；`README.md` L16 说明官方发布由 `runc.keyring` 中密钥签名，该密钥文件未选入归档；所选自写内容与归档未改动任何上游字节，本专题只引用许可文本与声明，不对许可作法律解释

## 仓库取舍与归档范围

固定提交下对象树共有 1,185 个叶子条目（`ls-tree -r`），其中模式 `100644` 普通文件 1,163 个、`100755` 可执行文件 21 个、`120000` 符号链接 1 个（`libcontainer/nsenter/test/escape.c`，其 blob 内容为普通文本路径，不是源码），0 个 gitlink；另有 145 个子目录树对象（`ls-tree -r -t -d`），加上根树共 146 棵 tree 对象。全部叶子 blob 总字节为 13,165,867。逐文件扫描结果为：1 个文件含 CR（`docs/Security-Audit.pdf`，222,551 字节，同时也是唯一非合法 UTF-8 文件），0 个空文件，0 个不小于 5,000,000 字节，6 个原始字节没有末尾换行（`nolfend_files`）。按“合法 UTF-8、无 CR、非空、严格小于 5 MB”筛选后的合规候选为 1,184 个。本目录归档其中 90 个，共 1006132 字节、30347 行；其余 1,095 个路径仅登记未复制。单文件最大为 `CHANGELOG.md`（112180 字节、2334 行）。

未选的 1,095 个路径按顶层目录分布为：vendor 828 个、libcontainer 94 个、tests 84 个、根目录 31 个、man 19 个、script 12 个、.github 10 个、internal 9 个、docs 4 个、types 2 个、.oss-scanner 1 个、contrib 1 个。其中 `vendor` 828 个按来源分布为：github.com 459 个、golang.org 357 个、cyphar.com 11 个、(files) 1 个；`libcontainer` 94 个按子目录分布为：(files) 22 个、configs 15 个、nsenter 12 个、integration 10 个、intelrdt 10 个、system 7 个、seccomp 5 个、apparmor 2 个、capabilities 2 个、exeseal 2 个、internal 2 个、utils 2 个、keys 1 个、logs 1 个、specconv 1 个。全树按顶层目录的完整分布为：vendor 844 个、libcontainer 135 个、tests 84 个、根目录 52 个、man 19 个、internal 17 个、script 12 个、.github 10 个、docs 8 个、types 2 个、.oss-scanner 1 个、contrib 1 个。已归档 90 个按顶层目录分布为：libcontainer 41 个、根目录 21 个、vendor 16 个、internal 8 个、docs 4 个。

选取原则是保留“项目文档与威胁模型 → OCI 配置结构/校验/specconv → CLI 与生命周期入口 → 命名空间/用户映射/能力/LSM/seccomp → rootfs/挂载/pathrs/exeseal → init/运行时/同步/控制台/网络/checkpoint → cgroups v1/v2/systemd → 许可与构建元数据”这条主链，并保证 `LICENSE` 与 `NOTICE` 完整保留。需要特别说明，runc 1.6.z 的 cgroup 实现已迁移到 vendor 中的独立模块 `github.com/opencontainers/cgroups v0.1.2`，因此本目录归档该模块的 8 个文件（`cgroups.go`、`config_linux.go`、`manager/new.go`、`fs/fs.go`、`fs2/fs2.go`、`fs2/memory.go`、`devices/ebpf_linux.go`、`systemd/v2.go`）来分析 v1/v2 资源限制与设备控制；`vendor/github.com/opencontainers/runtime-spec` 归档 2 个、`vendor/github.com/opencontainers/selinux` 2 个、`vendor/github.com/moby/sys/capability` 2 个、`vendor/github.com/seccomp/libseccomp-golang` 2 个作为配置、LSM、能力与 seccomp 的直接调用对象。

未选内容不影响本专题对上述主链的文本核对，但存在以下限制：`tests/` 84 个（集成测试与辅助脚本）未归档，无法逐项核对测试断言；`man/` 19 个与 `script/` 12 个未归档，无法核对 man 手册与构建/发布脚本细节；`.github/` 10 个、`types/` 2 个、`.oss-scanner/` 1 个与 `contrib/` 1 个未归档；未选的 `libcontainer` 94 个包括 `libcontainer` 根目录文件 22 个（例如 `container.go`、`process.go`、`restored_process.go` 等；CLI 的 `startContainer` 辅助位于根目录未选的 `utils.go`）、`configs` 根目录 15 个、`nsenter` 12 个、`integration` 10 个、`intelrdt` 10 个、`system` 7 个、`seccomp` 根目录 5 个、`apparmor` 2 个、`capabilities` 2 个（`capabilities.go` 已选，另一文件未选）、`exeseal` 2 个（`overlayfs_linux.go` 已选）、`internal` 2 个、`utils` 2 个、`keys` 1 个、`logs` 1 个（`logs.go` 已选，另一文件未选）、`specconv` 1 个（`example.go` 已选，另一文件未选）；未选的 `docs` 4 个为 `docs/Security-Audit.pdf`（含 CR 且非 UTF-8，故排除）、`docs/checkpoint-restore.md`、`docs/deprecated.md` 与 `docs/experimental.md`；根目录未选 31 个包括 `CONTRIBUTING.md`、`utils.go`、`start.go`、`state.go`、`pause.go`、`delete.go`、`features.go`、`runc.keyring` 等；`vendor` 其余 828 个为其它传递依赖（其中根目录 `vendor/modules.txt` 1 个、`github.com` 459 个、`golang.org` 357 个、`cyphar.com` 11 个），不直接参与本专题主链。归档不包含 Git 历史、其它分支、打包产物或运行环境。

这 90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件，并逐文件以 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核一致；90 个文件全部为合法 UTF-8、无 CR、非空、严格小于 5 MB，全部为 LF 换行，且 90 个文件全部有末尾换行（无末尾换行的 6 个文件均未选入归档）。归档保留原始字节，未转码、未补换行、未改任何字符。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与项目文档 | 14 | 214017 | 4648 |
| CLI 与生命周期入口 | 12 | 60659 | 2063 |
| OCI 配置、校验与 specconv | 15 | 147298 | 4385 |
| user namespace 与 capabilities | 6 | 35454 | 1389 |
| rootfs、挂载、pathrs 与 exeseal | 12 | 108560 | 3149 |
| init、运行时、nsenter、console、sync 与 checkpoint | 15 | 224440 | 7289 |
| LSM 与 seccomp | 8 | 148490 | 5163 |
| cgroups v1/v2（vendor） | 8 | 67214 | 2261 |
| 合计 | 90 | 1006132 | 30347 |

八组合计 90 个文件、1,006,132 字节、30,347 行；单文件最大为 `CHANGELOG.md`（112,180 字节、2,334 行）。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。五篇拆解注释从 90 个归档文件中节选了 71 个文件（去重后），其余 19 个归档文件只在主文、检测映射或本说明中按路径与行号引用，未被节选。

## 归档文件清单

下表列出全部 90 个归档文件的相对 tagdir 根路径 `runc-v1.6.1/` 的相对路径、字节数、行数与禁用字面量行数；可执行位模式与 SHA-256 可在逐文件校验时从归档文件与 `SHA256SUMS.txt` 核对。

| 相对路径 | 字节数 | 行数 | 禁用行数 |
| --- | ---: | ---: | ---: |
| `LICENSE` | 10758 | 191 | 0 |
| `NOTICE` | 515 | 17 | 0 |
| `README.md` | 14949 | 406 | 0 |
| `THREAT_MODEL.md` | 17869 | 305 | 0 |
| `SECURITY.md` | 399 | 8 | 0 |
| `VERSION` | 6 | 1 | 0 |
| `go.mod` | 930 | 29 | 0 |
| `Makefile` | 9216 | 283 | 2 |
| `CHANGELOG.md` | 112180 | 2334 | 9 |
| `docs/cgroup-v2.md` | 2627 | 70 | 1 |
| `docs/spec-conformance.md` | 1457 | 35 | 0 |
| `docs/systemd.md` | 6110 | 132 | 0 |
| `docs/terminals.md` | 17370 | 354 | 0 |
| `libcontainer/SPEC.md` | 19631 | 483 | 0 |
| `main.go` | 6941 | 247 | 0 |
| `create.go` | 2521 | 75 | 0 |
| `init.go` | 347 | 16 | 0 |
| `exec.go` | 8541 | 294 | 0 |
| `run.go` | 2902 | 89 | 0 |
| `spec.go` | 4593 | 150 | 0 |
| `update.go` | 13118 | 441 | 0 |
| `checkpoint.go` | 6129 | 182 | 0 |
| `restore.go` | 3460 | 129 | 0 |
| `events.go` | 6308 | 217 | 0 |
| `signals.go` | 3869 | 140 | 0 |
| `kill.go` | 1930 | 83 | 0 |
| `libcontainer/configs/config.go` | 19688 | 635 | 0 |
| `libcontainer/configs/config_linux.go` | 3276 | 97 | 0 |
| `libcontainer/configs/mount.go` | 219 | 7 | 0 |
| `libcontainer/configs/mount_linux.go` | 2705 | 84 | 0 |
| `libcontainer/configs/namespaces.go` | 72 | 5 | 0 |
| `libcontainer/configs/namespaces_linux.go` | 2749 | 134 | 0 |
| `libcontainer/configs/namespaces_syscall.go` | 1082 | 45 | 0 |
| `libcontainer/configs/network.go` | 3126 | 75 | 0 |
| `libcontainer/configs/intelrdt.go` | 910 | 23 | 0 |
| `libcontainer/configs/validate/validator.go` | 17745 | 568 | 0 |
| `libcontainer/configs/validate/rootless.go` | 2667 | 87 | 0 |
| `libcontainer/specconv/spec_linux.go` | 40198 | 1320 | 2 |
| `libcontainer/specconv/example.go` | 5043 | 220 | 0 |
| `vendor/github.com/opencontainers/runtime-spec/specs-go/config.go` | 47286 | 1067 | 0 |
| `vendor/github.com/opencontainers/runtime-spec/specs-go/version.go` | 532 | 18 | 0 |
| `libcontainer/internal/userns/userns_maps_linux.go` | 5437 | 186 | 0 |
| `libcontainer/internal/userns/userns_maps_linux.c` | 1998 | 81 | 0 |
| `libcontainer/internal/userns/usernsfd_linux.go` | 5327 | 157 | 0 |
| `libcontainer/capabilities/capabilities.go` | 4211 | 150 | 0 |
| `vendor/github.com/moby/sys/capability/capability_linux.go` | 13256 | 639 | 0 |
| `vendor/github.com/moby/sys/capability/capability.go` | 5225 | 176 | 0 |
| `libcontainer/rootfs_linux.go` | 63212 | 1848 | 3 |
| `libcontainer/mount_linux.go` | 10710 | 344 | 0 |
| `internal/pathrs/path.go` | 4354 | 111 | 0 |
| `internal/pathrs/root_pathrslite.go` | 3722 | 111 | 0 |
| `internal/pathrs/mkdirall.go` | 2271 | 59 | 0 |
| `internal/pathrs/mkdirall_pathrslite.go` | 2244 | 63 | 0 |
| `internal/pathrs/procfs_pathrslite.go` | 3158 | 108 | 0 |
| `internal/pathrs/retry.go` | 2046 | 66 | 0 |
| `internal/sys/opath_linux.go` | 1850 | 53 | 0 |
| `internal/sys/verify_inode_unix.go` | 957 | 30 | 0 |
| `libcontainer/utils/utils_unix.go` | 8857 | 234 | 1 |
| `libcontainer/exeseal/overlayfs_linux.go` | 5179 | 122 | 1 |
| `libcontainer/init_linux.go` | 24307 | 737 | 0 |
| `libcontainer/standard_init_linux.go` | 10551 | 312 | 0 |
| `libcontainer/setns_init_linux.go` | 5249 | 166 | 0 |
| `libcontainer/container_linux.go` | 36703 | 1190 | 1 |
| `libcontainer/process_linux.go` | 37333 | 1219 | 3 |
| `libcontainer/factory_linux.go` | 6216 | 219 | 0 |
| `libcontainer/console_linux.go` | 5704 | 166 | 1 |
| `libcontainer/network_linux.go` | 6919 | 182 | 0 |
| `libcontainer/sync.go` | 5382 | 203 | 0 |
| `libcontainer/state_linux.go` | 5513 | 245 | 0 |
| `libcontainer/nsenter/nsexec.c` | 37113 | 1236 | 2 |
| `libcontainer/nsenter/README.md` | 2254 | 44 | 0 |
| `libcontainer/logs/logs.go` | 1913 | 77 | 0 |
| `libcontainer/criu_linux.go` | 37033 | 1254 | 3 |
| `libcontainer/criu_opts_linux.go` | 2250 | 39 | 0 |
| `libcontainer/seccomp/config.go` | 4159 | 138 | 0 |
| `libcontainer/seccomp/seccomp_linux.go` | 11505 | 353 | 0 |
| `libcontainer/seccomp/patchbpf/enosys_linux.go` | 25832 | 758 | 3 |
| `libcontainer/apparmor/apparmor_linux.go` | 1590 | 61 | 0 |
| `vendor/github.com/opencontainers/selinux/go-selinux/label/label_linux.go` | 4504 | 149 | 0 |
| `vendor/github.com/opencontainers/selinux/go-selinux/selinux_linux.go` | 38729 | 1560 | 0 |
| `vendor/github.com/seccomp/libseccomp-golang/seccomp.go` | 41560 | 1366 | 1 |
| `vendor/github.com/seccomp/libseccomp-golang/seccomp_internal.go` | 20611 | 778 | 1 |
| `vendor/github.com/opencontainers/cgroups/cgroups.go` | 2882 | 86 | 0 |
| `vendor/github.com/opencontainers/cgroups/config_linux.go` | 6369 | 169 | 0 |
| `vendor/github.com/opencontainers/cgroups/manager/new.go` | 2413 | 77 | 0 |
| `vendor/github.com/opencontainers/cgroups/fs/fs.go` | 8214 | 319 | 0 |
| `vendor/github.com/opencontainers/cgroups/fs2/fs2.go` | 9794 | 371 | 0 |
| `vendor/github.com/opencontainers/cgroups/fs2/memory.go` | 6453 | 238 | 0 |
| `vendor/github.com/opencontainers/cgroups/devices/ebpf_linux.go` | 14262 | 430 | 0 |
| `vendor/github.com/opencontainers/cgroups/systemd/v2.go` | 16827 | 571 | 0 |

## 禁用字面量逐文件逐行登记

固定提交的归档原文中有 15 个文件共 34 行包含项目约定的禁用字面量；因归档保留原始字节，这些行保持原样。为避免在自写文档中复现已禁字面量，以下用类别代号登记：类别 A（大写待办标记）、类别 B（大写修复类标记）、类别 C（注释起始标记）。下列行号均为相对归档根目录 `上游原文/runc-v1.6.1/` 的 1-based 行号；这些行均未进入任何自写文档正文、注释讲解或节选代码块。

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

总计 15 个文件、34 行：`CHANGELOG.md` 9 行，`Makefile` 2 行，`docs/cgroup-v2.md` 1 行，`libcontainer/console_linux.go` 1 行，`libcontainer/container_linux.go` 1 行，`libcontainer/criu_linux.go` 3 行，`libcontainer/exeseal/overlayfs_linux.go` 1 行，`libcontainer/nsenter/nsexec.c` 2 行，`libcontainer/process_linux.go` 3 行，`libcontainer/rootfs_linux.go` 3 行，`libcontainer/seccomp/patchbpf/enosys_linux.go` 3 行，`libcontainer/specconv/spec_linux.go` 2 行，`libcontainer/utils/utils_unix.go` 1 行，`vendor/github.com/seccomp/libseccomp-golang/seccomp.go` 1 行，`vendor/github.com/seccomp/libseccomp-golang/seccomp_internal.go` 1 行。

## 无末尾换行清单

固定提交全树有 6 个路径的原始 blob 没有末尾换行；它们全部未选入本目录归档，因此归档的 90 个文件均不存在无末尾换行情况。6 个路径为：

- `libcontainer/nsenter/test/escape.c`：11 字节、1 行，模式 `120000`（未归档）。
- `vendor/github.com/aperturerobotics/protobuf-go-lite/.ignore`：42 字节、5 行，模式 `100644`（未归档）。
- `vendor/github.com/aperturerobotics/protobuf-go-lite/LICENSE`：1752 字节、31 行，模式 `100644`（未归档）。
- `vendor/github.com/docker/go-units/MAINTAINERS`：1126 字节、46 行，模式 `100644`（未归档）。
- `vendor/github.com/urfave/cli/v3/autocomplete/powershell_autocomplete.ps1`：719 字节、16 行，模式 `100644`（未归档）。
- `vendor/github.com/vishvananda/netlink/CHANGELOG.md`：59 字节、5 行，模式 `100644`（未归档）。

## SHA 清单说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,901 字节，自身 SHA-256 为 `cea1c1837a6836dadc40e6f5cacdc676144291a2dbbbd7415d9e26f9464ed880`。清单为 UTF-8 无 BOM、LF 换行、末尾有换行；每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + `runc-v1.6.1/<相对路径>`”，按路径的 Unicode 码点顺序排序，仅覆盖 90 个归档文件，不包含本说明 `上游原文/README.md` 与清单自身。首行为 `56ba86b151b479ce18cd8c834186bafc63ea386456ce1822ae5cad47cf350aa0  runc-v1.6.1/CHANGELOG.md`，末行为 `e8d46a12d9ba6c24e2d0eac377c0c5d5af4fd87901b31cc6ad3a2e386794b929  runc-v1.6.1/vendor/github.com/seccomp/libseccomp-golang/seccomp_internal.go`。

## 复验方法与静态边界

复验时可在专题的 `上游原文` 目录下对 `SHA256SUMS.txt` 执行兼容 `sha256sum -c` 的校验，确认 90 个文件字节与清单一致；也可对任意归档路径重新用 `git -C sub_runc cat-file blob 37b7bd4ed6b544b5fe01ef2787252aff23531f21:<路径>` 读取对象库原始字节，核对长度、SHA-1 与 SHA-256。归档文件的行号以 `splitlines()` 口径核对；本目录与所有自写文档不包含任何构建产物、不安装或运行依赖，未安装、未编译、未执行、未实测任何被分析程序或测试。需要进一步理解主链时可阅读 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/runc容器配置与隔离边界.md)。

<!-- kb-navigation:start -->

- [runc-v1.6.1/](runc-v1.6.1/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
