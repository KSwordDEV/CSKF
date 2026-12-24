# 拆解注释索引：runc 容器配置与隔离边界

本目录包含五篇逐段拆解注释，对 runc 标签 `v1.6.1`（annotated tag 对象 `7de8a318ee65923cba40fbf48a0f224ddac77348`，解引用提交 `37b7bd4ed6b544b5fe01ef2787252aff23531f21`，提交日期 2026-12-18）的威胁模型与规范边界、OCI 配置与校验、命令入口、命名空间与用户映射、rootfs 与路径安全、能力与 LSM、seccomp、cgroups v1/v2 与 systemd 驱动、容器运行时同步协议、检查点恢复与项目元数据做原文节选和导读。五篇共 132 处节选，覆盖 71 个归档文件，全部节选由构建脚本从 `上游原文/runc-v1.6.1/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 runc、Go、CRIU、libseccomp、libpathrs 或任何依赖，未运行任何容器、钩子或测试，结论未执行、未实测。

相关页面：[专题主文](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[上游原文说明](../上游原文/README.md)、[SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-OCI配置校验与命令入口注释.md](01-OCI配置校验与命令入口注释.md) | 28 | 11 | `THREAT_MODEL.md` L23-L109（节选 23-44、58-72、81-109）<br>`docs/spec-conformance.md` L1-L17（节选 1-17）<br>`vendor/github.com/opencontainers/runtime-spec/specs-go/config.go` L6-L262（节选 6-36、223-262）<br>`libcontainer/configs/config.go` L95-L635（节选 95-160、418-455、536-555、577-635）<br>`libcontainer/configs/mount_linux.go` L9-L64（节选 9-64）<br>`libcontainer/configs/validate/validator.go` L21-L446（节选 21-55、59-81、142-172、182-223、257-316、398-446）<br>`libcontainer/configs/validate/rootless.go` L14-L87（节选 14-87）<br>`libcontainer/specconv/spec_linux.go` L459-L1320（节选 459-483、641-678、772-824、1074-1088、1091-1126、1188-1240、1279-1320）<br>`main.go` L88-L160（节选 88-160）<br>`create.go` L11-L75（节选 11-75）<br>`exec.go` L168-L207（节选 168-207） |
| [02-命名空间用户映射与rootfs路径注释.md](02-命名空间用户映射与rootfs路径注释.md) | 26 | 14 | `libcontainer/configs/namespaces_linux.go` L10-L134（节选 10-47、73-134）<br>`libcontainer/nsenter/nsexec.c` L35-L1229（节选 35-53、729-800、859-947、1014-1088、1089-1124、1130-1164、1173-1229）<br>`libcontainer/internal/userns/userns_maps_linux.go` L23-L171（节选 23-37、112-171）<br>`libcontainer/internal/userns/userns_maps_linux.c` L32-L81（节选 32-81）<br>`libcontainer/internal/userns/usernsfd_linux.go` L77-L108（节选 77-108）<br>`libcontainer/capabilities/capabilities.go` L100-L150（节选 100-150）<br>`libcontainer/rootfs_linux.go` L178-L1071（节选 178-244、449-523、546-638、695-755、1008-1071）<br>`libcontainer/mount_linux.go` L253-L344（节选 253-344）<br>`internal/pathrs/path.go` L34-L86（节选 34-86）<br>`internal/pathrs/root_pathrslite.go` L35-L68（节选 35-68）<br>`internal/pathrs/mkdirall_pathrslite.go` L29-L63（节选 29-63）<br>`internal/pathrs/procfs_pathrslite.go` L48-L101（节选 48-101）<br>`libcontainer/utils/utils_unix.go` L41-L90（节选 41-90）<br>`libcontainer/exeseal/overlayfs_linux.go` L53-L122（节选 53-122） |
| [03-能力LSM与seccomp边界注释.md](03-能力LSM与seccomp边界注释.md) | 26 | 13 | `libcontainer/capabilities/capabilities.go` L50-L75（节选 50-75）<br>`vendor/github.com/moby/sys/capability/capability_linux.go` L28-L439（节选 28-34、45-95、385-439）<br>`libcontainer/apparmor/apparmor_linux.go` L15-L61（节选 15-61）<br>`vendor/github.com/opencontainers/selinux/go-selinux/label/label_linux.go` L33-L149（节选 33-93、116-149）<br>`vendor/github.com/opencontainers/selinux/go-selinux/selinux_linux.go` L762-L1198（节选 1046-1088、1124-1198、762-776）<br>`libcontainer/seccomp/config.go` L14-L113（节选 14-42、81-113）<br>`libcontainer/seccomp/seccomp_linux.go` L32-L168（节选 32-71、72-132、142-168）<br>`libcontainer/seccomp/patchbpf/enosys_linux.go` L604-L758（节选 604-650、729-758）<br>`vendor/github.com/seccomp/libseccomp-golang/seccomp.go` L1029-L1142（节选 1029-1079、1093-1142）<br>`vendor/github.com/seccomp/libseccomp-golang/seccomp_internal.go` L194-L242（节选 194-242）<br>`libcontainer/init_linux.go` L300-L513（节选 300-368、468-513）<br>`libcontainer/standard_init_linux.go` L51-L311（节选 51-127、139-208、232-311）<br>`libcontainer/setns_init_linux.go` L66-L139（节选 66-139） |
| [04-cgroups资源限制与容器运行时注释.md](04-cgroups资源限制与容器运行时注释.md) | 26 | 15 | `vendor/github.com/opencontainers/cgroups/cgroups.go` L26-L86（节选 26-86）<br>`vendor/github.com/opencontainers/cgroups/config_linux.go` L17-L116（节选 17-51、53-116）<br>`vendor/github.com/opencontainers/cgroups/manager/new.go` L17-L77（节选 17-77）<br>`vendor/github.com/opencontainers/cgroups/fs/fs.go` L98-L255（节选 98-148、224-255）<br>`vendor/github.com/opencontainers/cgroups/fs2/fs2.go` L66-L308（节选 66-104、219-283、285-308）<br>`vendor/github.com/opencontainers/cgroups/fs2/memory.go` L21-L78（节选 21-78）<br>`vendor/github.com/opencontainers/cgroups/devices/ebpf_linux.go` L367-L430（节选 367-430）<br>`vendor/github.com/opencontainers/cgroups/systemd/v2.go` L244-L421（节选 244-334、336-421）<br>`libcontainer/container_linux.go` L296-L741（节选 296-386、680-741）<br>`libcontainer/process_linux.go` L789-L1074（节选 789-840、906-980、1020-1074）<br>`libcontainer/sync.go` L18-L159（节选 18-64、90-159）<br>`libcontainer/factory_linux.go` L35-L172（节选 35-103、108-172）<br>`libcontainer/console_linux.go` L51-L166（节选 51-94、140-166）<br>`libcontainer/network_linux.go` L63-L140（节选 63-140）<br>`libcontainer/state_linux.go` L39-L82（节选 39-82） |
| [05-生命周期检查点信号日志与许可注释.md](05-生命周期检查点信号日志与许可注释.md) | 26 | 19 | `README.md` L8-L24（节选 8-24）<br>`SECURITY.md` L1-L8（节选 1-8）<br>`LICENSE` L1-L20（节选 1-20）<br>`NOTICE` L1-L17（节选 1-17）<br>`VERSION` L1-L1（节选 1-1）<br>`go.mod` L1-L29（节选 1-29）<br>`Makefile` L27-L65（节选 27-65）<br>`CHANGELOG.md` L9-L78（节选 9-38、40-78）<br>`docs/cgroup-v2.md` L17-L33（节选 17-33）<br>`docs/systemd.md` L16-L43（节选 16-43）<br>`docs/terminals.md` L23-L64（节选 23-64）<br>`checkpoint.go` L54-L116（节选 54-116）<br>`restore.go` L90-L129（节选 90-129）<br>`libcontainer/criu_opts_linux.go` L13-L39（节选 13-39）<br>`libcontainer/criu_linux.go` L326-L1237（节选 326-386、582-620、946-1000、1026-1075、1134-1190、1191-1237）<br>`events.go` L32-L109（节选 32-109）<br>`signals.go` L14-L115（节选 14-56、71-115）<br>`libcontainer/logs/logs.go` L17-L52（节选 17-52）<br>`libcontainer/nsenter/README.md` L1-L41（节选 1-41） |
| 合计 | 132 | 71 | 五篇合计覆盖 71 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 71 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/runc-v1.6.1/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 逐行校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-OCI配置校验与命令入口注释.md) | 第 2、3、4、15、16 章 | `THREAT_MODEL.md` 的核心原则、信任边界、配置字段分组；`docs/spec-conformance.md` 的规范偏差；runtime-spec 顶层与 Linux 字段；`configs.Config`、钩子常量与命令钩子超时；`validate` 的校验顺序、rootfs、挂载命名空间、用户/Cgroup/时间命名空间、sysctl、绑定与 idmapped 挂载、rootless 检查；`specconv` 的网络与用户命名空间默认处理、挂载转换、cgroup 路径、用户映射缓存、seccomp 转换与钩子转换；`main.go`、`create.go`、`exec.go` 入口 |
| [02](02-命名空间用户映射与rootfs路径注释.md) | 第 5、6、7、8、9 章 | 命名空间常量与集合；`nsexec.c` 的同步枚举、入口准备、stage-0、stage-1 与 stage-2；`userns` 映射快速/慢速读取、C 辅助与临时用户命名空间进程；能力集先降后设与 ambient 处理；`prepareRootfs`、`tmpcopyup`、`copyDirEntry`、挂载点创建、`checkProcMount`、`mountFd`；`pathrs` 词法清理、根内打开/创建、MkdirAll、procfs 打开；fd 清理与可执行文件封存 |
| [03](03-能力LSM与seccomp边界注释.md) | 第 7、8、10 章 | `capabilities.New` 的告警策略；moby 能力包的能力有效性、最高能力探测与集合应用；AppArmor 启用检测与 exec 标签；SELinux 标签初始化、重标记、MCS 分配、敏感路径排除与键标签；seccomp 动作/架构/标志转换、Notify 限制、过滤器构建、标志映射、ENOSYS 补丁、libseccomp 过滤属性与 API 级别；`finalizeNamespace`、`setupUser`、标准 init 与 setns init |
| [04](04-cgroups资源限制与容器运行时注释.md) | 第 11、12、13、14 章 | cgroups `Manager` 接口、配置与资源结构、管理器选择；cgroup v1/v2 的 Apply/Set/AddPid、`Unified` 写入、内存限制、设备 eBPF 与 systemd v2 驱动；容器 `start`、`newInitConfig`、`initProcess` 启动与同步循环；`sync.go` 协议与 `SCM_RIGHTS`；工厂 Create/Load、控制台 pty 句柄与绑定、网络设备跨命名空间迁移、状态销毁 |
| [05](05-生命周期检查点信号日志与许可注释.md) | 第 1、3、14、15、16 章 | `README.md`、`SECURITY.md`、`LICENSE`、`NOTICE`、`VERSION`、`go.mod`；`Makefile` 构建参数、`CHANGELOG.md` v1.6.1 与 v1.6.0 修复、cgroup v2/systemd/terminals 文档；`checkpoint.go`、`restore.go`、`CriuOpts`、CRIU 检查点与恢复、通知处理与状态 fd；`events.go`、`signals.go`、`logs.go` 与 `nsenter/README.md` |

## 使用说明

每篇先给出分组标题，再以 `### N.` 连续编号列出节选。每个小节由“原文件 `路径` L起-止：”标记行、紧邻的代码围栏和中文讲解组成；编码代理或读者可据标记行在归档中直接定位原文。所有中文讲解只依据归档文本与固定提交的静态阅读，不包含运行结果。

## 复验方法

可在知识库根目录使用 `sha256sum -c` 或任意兼容实现校验 `上游原文/SHA256SUMS.txt`，再按标记行核对节选是否与归档行逐行一致；本库自检脚本按同一规则检查节选数、覆盖文件数、围栏、禁用字面量与相对链接。归档目录 `上游原文/runc-v1.6.1/` 内文件字节保持原始状态，未安装、未编译、未执行。

<!-- kb-navigation:start -->

- [01-OCI配置校验与命令入口注释.md](01-OCI配置校验与命令入口注释.md)
- [02-命名空间用户映射与rootfs路径注释.md](02-命名空间用户映射与rootfs路径注释.md)
- [03-能力LSM与seccomp边界注释.md](03-能力LSM与seccomp边界注释.md)
- [04-cgroups资源限制与容器运行时注释.md](04-cgroups资源限制与容器运行时注释.md)
- [05-生命周期检查点信号日志与许可注释.md](05-生命周期检查点信号日志与许可注释.md)

<!-- kb-navigation:end -->
