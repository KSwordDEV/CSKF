# runc 容器配置与隔离边界

本专题以 runc 仓库（标签 `v1.6.1`，annotated tag 对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交日期 2026-12-18）为样本，拆解“不可信容器 rootfs、可写卷与容器内进程进入运行时”这条链路上，威胁模型与 OCI 配置字段、校验器与 specconv 转换、CLI 入口、命名空间与 nsexec 三阶段、用户命名空间映射与 capabilities、AppArmor 与 SELinux、seccomp 规则与 ENOSYS 补丁、rootfs 与挂载及 pathrs 路径安全、init 收尾流程、cgroups v1/v2 与设备 eBPF/systemd 驱动、容器运行时同步协议、console 与网络、检查点恢复、事件/信号/日志分别在哪些检查点被约束：runc 如何区分“可信配置”与“不可信内容”，校验器在何处拒绝配置或只给警告，`nsexec.c` 如何通过三阶段克隆与同步完成用户映射和 PID 命名空间进入，`tmpcopyup` 与 `copyDirEntry` 如何修复符号链接跟随问题，`/proc` 挂载白名单与 `O_NOFOLLOW`/`O_PATH`/`O_EXCL` 文件句柄操作如何抵御路径穿越，capabilities/AppArmor/SELinux/seccomp 在什么条件下降级为告警，cgroup v2 的 `Unified`、设备 eBPF 与 systemd 属性如何映射，以及 init 与父进程通过 JSON + `SCM_RIGHTS` 同步的握手顺序。重点不在于“如何调用 `runc` 运行容器”，而在于“配置声明了什么、源码检查什么、内核最终看到什么、检测方能在日志与文件/进程/系统调用面看到什么，哪些结论只是静态推演”。

内容全部来自固定提交对象库归档文件、规范文档、威胁模型、构建文本与许可声明的静态阅读和文本分析。未安装、未编译、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs、systemd、容器引擎、编译器或任何依赖；未创建或运行任何容器、钩子、seccomp 过滤器、cgroup 写入、检查点恢复、测试或服务；未做网络探测。核对的是上游文件字节与本地 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、威胁模型/信任边界/OCI 字段、校验器不变量与容错、specconv 转换、命名空间/nsexec 三阶段/用户映射、capabilities/AppArmor/SELinux、seccomp/ENOSYS 补丁、rootfs/挂载/pathrs/exeseal、init 流程/用户/LSM/seccomp/exec、cgroups v1/v2/设备 eBPF/systemd、容器运行时/进程/同步协议、控制台/网络/状态机/销毁暂停恢复、检查点恢复/CRIU/事件/信号/日志、构建元数据/许可/v1.6.1 修复声明、检测衔接/已知缺口/静态边界 |
| [检测映射.md](检测映射.md) | 7 层观测面、关键配置与输出判据、日志/结果/文件/网络证据、九条行为链 C1～C9、日志指标与审计观测点、查询与验证方向草稿（未执行）、盲区与隔离验证设计（未执行）；明确不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、使用说明、复验方法与 `SHA256SUMS.txt` 说明 |
| [拆解注释/01-OCI配置校验与命令入口注释.md](拆解注释/01-OCI配置校验与命令入口注释.md) | `THREAT_MODEL.md` 的核心原则/信任边界/配置字段分组，`docs/spec-conformance.md` 的规范偏差，runtime-spec 顶层/Linux 字段，`configs.Config` 与钩子命令超时，`validator.go` 的校验顺序/rootfs/挂载命名空间/用户命名空间/sysctl/绑定与 idmapped 挂载，`rootless.go`，`specconv/spec_linux.go` 的配置/挂载/cgroup/userns/seccomp/钩子转换，`main.go`/`create.go`/`exec.go` 入口（28 处节选） |
| [拆解注释/02-命名空间用户映射与rootfs路径注释.md](拆解注释/02-命名空间用户映射与rootfs路径注释.md) | 命名空间常量/集合，`nsexec.c` 同步枚举与三阶段，`userns` 映射读取快速/慢速路径与 C 辅助，临时用户命名空间进程，capabilities 应用，`prepareRootfs`、`tmpcopyup`、`copyDirEntry`、`createOpenMountpoint`、`checkProcMount`、`mountFd`，`pathrs` 词法清理/根内打开创建/MkdirAll/procfs 打开，fd 清理与 exeseal overlayfs（26 处节选） |
| [拆解注释/03-能力LSM与seccomp边界注释.md](拆解注释/03-能力LSM与seccomp边界注释.md) | capabilities 构造告警与内核能力探测/应用，AppArmor 启用检测与 exec 标签，SELinux 标签初始化/重标记/MCS 分配/敏感路径排除/键标签，seccomp 动作架构标志、Notify 限制、过滤器构建、ENOSYS 补丁、libseccomp 过滤属性与 API 级别，`finalizeNamespace`、`setupUser`、标准 init 与 setns init（26 处节选） |
| [拆解注释/04-cgroups资源限制与容器运行时注释.md](拆解注释/04-cgroups资源限制与容器运行时注释.md) | cgroups `Manager` 接口/配置/资源结构/管理器选择，fs v1 与 fs2 v2 的 Apply/Set/AddPid/Unified/内存限制，设备 eBPF，systemd v2 资源翻译与 Apply，容器 `start`/`newInitConfig`，`initProcess` 启动与同步循环，`sync.go` JSON + `SCM_RIGHTS`，工厂 Create/Load，console pty 校验与绑定，网络设备迁移，状态销毁（26 处节选） |
| [拆解注释/05-生命周期检查点信号日志与许可注释.md](拆解注释/05-生命周期检查点信号日志与许可注释.md) | `README.md`/`SECURITY.md`/`LICENSE`/`NOTICE`/`VERSION`/`go.mod`，`Makefile` 构建参数，`CHANGELOG.md` v1.6.1 与 v1.6.0 修复，cgroup v2/systemd/terminals 文档，`checkpoint.go`/`restore.go`/`CriuOpts`/CRIU 检查点恢复与通知，`events.go`/`signals.go`/`logs.go` 与 `nsenter/README.md`（26 处节选） |
| [上游原文/README.md](上游原文/README.md) | 固定版本与许可、仓库取舍与归档范围、8 组体量、全部 90 个归档路径与字节/行数、15 个文件 34 行禁用字面量逐行登记、无末尾换行清单、SHA 清单信息与复验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 行 SHA-256 清单，格式 `<64位小写sha256>  runc-v1.6.1/<相对路径>`，按路径 Unicode 码点排序；清单自身 SHA-256 为 `cea1c1837a6836dadc40e6f5cacdc676144291a2dbbbd7415d9e26f9464ed880` |

## 固定版本与归档概览

- 上游：<https://github.com/opencontainers/runc>，标签 `v1.6.1`（annotated tag，标签对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，标签者 `Kir Kolyshkin <kolyshkin@gmail.com>`，标签时间 `2026-12-18T13:02:03+00:00`，附 PGP 签名但未验证），解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交树 `8dd8770832d1ac9f8ba7de06d607d4767e9b40ae`，父提交 `77afd60111f6b9071a32d57c04673776facbd615`，作者/提交者 `Kir Kolyshkin <kolyshkin@gmail.com>`，作者时间 `2026-12-18T11:46:51+00:00`，提交时间 `2026-12-18T12:50:00+00:00`。
- 版本声明：`VERSION` 为 `1.6.1`；`go.mod` 声明 Go 1.26.0 与 `runtime-spec v1.3.0`、`opencontainers/cgroups v0.1.2`、`cyphar.com/go-pathrs v0.2.7`、`selinux v1.15.1`、`libseccomp-golang v0.12.0`、`go-criu/v8 v8.5.0` 等；`CHANGELOG.md` 首段标题 `[1.6.1] - 2026-12-17`。
- 归档规模：固定提交对象树 1,185 个叶子条目（1,184 个普通文件 + 1 个符号链接，0 gitlink）、145 个子目录树对象（加根树 146 棵）、总 blob 13,165,867 字节；含 CR 且非 UTF-8 1 个（`docs/Security-Audit.pdf`）、空文件 0、≥5 MB 0、无末尾换行 6、合规候选 1,184；本专题归档 90 个文件（1,006,132 字节、30,347 行），未选 1,095 个路径仅登记不复制；单文件最大 `CHANGELOG.md`（112,180 字节、2,334 行）。
- 归档分组：根目录、许可与项目文档 14 个（214,017 字节、4,648 行）；CLI 与生命周期入口 12 个（60,659 字节、2,063 行）；OCI 配置、校验与 specconv 15 个（147,298 字节、4,385 行）；user namespace 与 capabilities 6 个（35,454 字节、1,389 行）；rootfs、挂载、pathrs 与 exeseal 12 个（108,560 字节、3,149 行）；init、运行时、nsenter、console、sync 与 checkpoint 15 个（224,440 字节、7,289 行）；LSM 与 seccomp 8 个（148,490 字节、5,163 行）；cgroups v1/v2（vendor `opencontainers/cgroups v0.1.2`）8 个（67,214 字节、2,261 行）。
- 禁用字面量：归档原文 15 个文件共 34 行包含项目约定禁用字面量，已在 `上游原文/README.md` 与本专题来源说明逐文件逐行登记（类别代号 A/B/C，不复写原词）；90 个归档文件原始字节保留，自写文档与节选避开这些行。
- 许可：`LICENSE` 为 Apache License 2.0 全文（191 行、10,758 字节）；`NOTICE`（17 行、515 字节、无末尾换行）含版权与出口管制声明；详细来源、未复制来源、取得校验、未执行声明与已知缺口见 [来源说明](../../../参考资料/来源说明/红队与对抗/runc容器配置与隔离边界.md)。

## 静态边界与使用方式

本专题严格保持静态阅读边界：没有安装、编译、启动或执行任何被分析程序与依赖，没有运行容器、钩子、过滤器、检查点恢复、命令或测试；归档与 SHA 清单仅用于固定原文核对，不构成运行验证或漏洞验证。[检测映射.md](检测映射.md) 中的层次、C1～C9 行为链、指标、查询方向与隔离验证设计均为未执行、未实测的静态草稿，不构成可部署规则。五篇拆解注释的节选由生成脚本从 `上游原文/runc-v1.6.1/` 按 1-based 闭区间逐行抽取，未修改任何字符，每篇都包含“原文件 `路径` L起-止：”标记行与紧邻代码围栏，中文讲解不含禁用原词；可按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验归档字节，再按标记行复核节选行号与内容。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
