# 容器运行时检测

本文对应 `RED-HANDOFF.md` 的 R-AUDIT-43 行，聚焦自写检测规则、逃逸与异常挂载/特权/命名空间行为观测、规则测试与误报语料，并链接库内已有逃逸机制材料。全文只做规则推导与核对清单，示例镜像、容器名、路径与网段均使用 `<UPPER>` 占位符或私网/文档网段，不写真实 C2 与目标地址。证据状态：**静态摘录**（对照固定 commit 的 Falco 规则与 Moby seccomp 代码摘录，未在本机加载 Falco/eBPF 探针或重放真实逃逸流量）。

## 1. 范围、上游原文与库内链接

机制拆解基于以下库内原文副本，完整来源、commit、许可与校验值见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：

- [falco-rules: falco_rules.yaml](上游原文/falco-rules/rules/falco_rules.yaml)、[falco-incubating_rules.yaml](上游原文/falco-rules/rules/falco-incubating_rules.yaml)、[registry.yaml](上游原文/falco-rules/registry.yaml)
- [moby: seccomp_linux.go](上游原文/moby/daemon/seccomp_linux.go)、[oci_linux.go](上游原文/moby/daemon/oci_linux.go)

库内已有机制与检测材料（相对链接）：[容器逃逸机制与源码拆解](../容器逃逸/机制与源码拆解.md)、[容器逃逸检测映射](../容器逃逸/检测映射.md)、[runc 容器配置与隔离边界](../runc容器配置与隔离边界/README.md)、[K8s 逃逸条件命令卡](../命令卡/K8s命令卡/逃逸条件.md)。自写规则应复用这些材料里的 syscall、cgroup v1 `release_agent`、seccomp 与命名空间边界定义，不重复造机制解释。

## 2. 机制与材料拆解

### 2.1 逃逸与特权行为的上游规则条件

`falco_rules.yaml` 中 `Detect release_agent File Container Escapes` 的条件为 `open_write and container and fd.name endswith release_agent`，描述直接指出「By running a container with certains capabilities, a privileged user can modify release_agent file and escape from the container」，对应库内 [cgroup v1 release_agent 权限校验拆解](../容器逃逸/拆解注释/02-linux-cgroup-v1-release_agent权限校验.md)。`Debugfs Launched in Privileged Container` 条件为 `spawned_process and container and container.privileged=true and proc.name=debugfs`，描述明确限定为「more narrow scope」，只覆盖特权容器内的 `debugfs` 进程名。

`falco-incubating_rules.yaml` 中 `Change namespace privileges via unshare` 条件为 `evt.type=unshare and container and not thread.cap_permitted contains CAP_SYS_ADMIN`，描述说明无 `CAP_SYS_ADMIN` 的容器用户可用 `unshare` 配合 `CLONE_NEWNS`/`CLONE_NEWUSER` 创建新命名空间获取权限，并建议「block the unshare system call via seccomp if it is not needed」，tags 含 `T1611`。`Change thread namespace` 以 `evt.type=setns` 为起点，描述同时涵盖容器创建与 `nsenter --target 1` 跳出容器两条路径，因此排除了大量宿主容器运行时进程（`container.id=host` 下的 `docker_binaries`、`k8s_binaries`、`runc`、`containerd` 以及 CNI 插件等），并要求按环境 profile 调优。

`Launch Privileged Container` 条件为 `container_started and container.privileged=true` 并排除 `falco_privileged_containers`、`user_privileged_containers`、`redhat_image` 等基线列表，tags 含 `T1610`；`Mount Launched in Privileged Container` 条件为 `spawned_process and container and container.privileged=true and proc.name=mount` 加上 GKE/AKS/EKS 已知挂载与用户白名单排除，tags 含 `T1611`。`Contact cloud metadata service from container` 条件为 `outbound and container and fd.sip="169.254.169.254" and not user_known_metadata_access`，描述已提示该规则范围窄且可能产生噪声；其上游 tags 写有 `T1565`，技术归属应按现场 ATT&CK 版本 **写卡时核对**。

### 2.2 seccomp 与 OCI 配置边界

`moby/daemon/seccomp_linux.go` 的 `WithSeccomp` 根据容器配置选择 `seccomp.GetDefaultProfile(s)`、`seccomp.LoadProfile(c.SeccompProfile, s)` 或 `daemon.seccompProfile`，并在 `daemon.seccompProfilePath == dconfig.SeccompProfileUnconfined` 时绕过默认配置；内核未启用 seccomp 时输出警告 `seccomp is not enabled in your kernel, running container without default profile`。`daemon/oci_linux.go` 生成 Linux OCI 规范，承载特权与能力字段。检测侧据此建立前置判断：只有确认运行时实际加载的 seccomp profile 与 capability 集合，才能解释为何 `unshare`/`mount`/`setns` 事件出现或缺失。

### 2.3 规则测试与误报语料矩阵

| 测试类别 | 最小输入条件 | 预期观测字段 | 典型误报来源 |
| --- | --- | --- | --- |
| `release_agent` 写入 | cgroup v1 挂载可见、特权容器、含 `CAP_SYS_ADMIN` 或等价能力 | `evt.type=open_write`、`fd.name` 以 `release_agent` 结尾 | 宿主 cgroup 管理工具、旧版监控 agent |
| 特权容器挂载 | 特权或 `CAP_SYS_ADMIN` 容器、`mount` 进程可见 | `container.privileged=true`、`proc.name=mount`、`evt.arg.flags` | CSI/CNI 初始化、节点存储插件、备份容器 |
| `unshare` 提权 | 容器内无 `CAP_SYS_ADMIN`、内核允许 user namespace | `evt.type=unshare`、`thread.cap_permitted` 不含 `CAP_SYS_ADMIN` | 沙箱化构建工具、rootless 容器运行时 |
| `setns` 跨命名空间 | 可见 `setns` syscall 与目标进程/命名空间 | `evt.type=setns`、`proc.name`、`container.id` | 容器创建、调试命令、网络插件 |
| 元数据访问 | 容器网络可路由到 `169.254.169.254` | `outbound`、`fd.sip`、`proc.name` | 合法 SDK 读取实例角色与 IMDSv2 token |

矩阵中「最小输入条件」用于判断规则在靶场是否具备触发前提；条件不满足时告警缺失属于覆盖缺口，不能解释为行为不存在。

## 3. 自写规则样例（静态推导，未加载运行）

以下规则只作为离线推导样例；`msg` 使用 `<LAB_PREFIX>` 占位，阈值与白名单须按靶场基线替换，上线前用 `falco --validate` 类语法校验并回归误报语料。

```yaml
# 输入：Falco/sysdig 系统调用事件（evt.type、container.*、fd.*、thread.cap_permitted）。
# 用途：在特权容器内捕获挂载与 namespace 切换的组合逃逸线索；不产生阻断动作。
- rule: <LAB_RULE_NAME> privileged mount and namespace switch
  desc: 特权容器内出现 mount 或 setns/unshare 行为时标注为逃逸候选，需结合白名单复核。
  condition: >
    container and container.privileged=true
    and ((evt.type=mount and proc.name=mount)
         or evt.type in (setns, unshare))
    and not <LAB_KNOWN_WORKLOADS>
  output: >
    <LAB_PREFIX> container escape candidate (evt=%evt.type proc=%proc.name
    container=%container.id image=%container.image.repository user=%user.name
    cap_permitted=%thread.cap_permitted fd=%fd.name)
  priority: WARNING
  tags: [container, mitre_privilege_escalation, T1611]
```

条件：仅用于隔离靶场规则测试；`<LAB_KNOWN_WORKLOADS>` 需列出经过审批的运维/容器网络插件宏，不照抄上游通用排除清单直接上线。
检测/噪声：合法 CSI 驱动、CNI 初始化、容器运行时自身与备份代理会在特权容器内执行 `mount`/`setns`；应叠加镜像仓库白名单、启动时间窗与进程父子树降噪。

## 4. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| cgroup `release_agent` 写入 | `evt.type=open_write`、`fd.name endswith release_agent`、`container.id`、`container.privileged` | 仅 cgroup v1 路径存在；cgroup v2 无 `release_agent` 时不适用，见逃逸机制拆解 |
| 特权容器内挂载/调试 | `container.privileged=true`、`proc.name=mount|debugfs`、`evt.arg.flags`、`proc.cmdline` | 存储插件、K8s 节点组件与诊断容器会命中；按镜像与用户白名单收敛 |
| 命名空间切换 | `evt.type=setns|unshare`、`thread.cap_permitted`、`proc.name`、`proc.pname` | 容器创建、CNI、runc/containerd 正常调用 `setns`；`unshare` 在非 `CAP_SYS_ADMIN` 容器内风险更高 |
| 宿主边界与 ptrace | `evt.type=ptrace`、`kernel.module_load`、`container.id=host`、宿主 QMP/容器 socket 访问 | 调试器、性能分析与安全产品会触发；核对容器到宿主进程的方向 |
| 元数据与凭据访问 | `outbound`、`fd.sip="169.254.169.254"`、容器凭据端点域名或路径、`proc.name` | 合法 SDK 访问 IMDSv2 属正常；结合进程归因与网络策略区分 |
| seccomp 前置状态 | `daemon/seccomp_linux.go` 默认/自定义/Unconfined 分支、容器 `SecurityProfile` 字段 | 仅凭告警无法判断规则是否因 seccomp 缺失而漏报；需核对运行时配置 |

ATT&CK 映射：已确认 `T1611`（Escape to Host，`release_agent`/`mount`/`unshare`/`setns` 逃逸候选）、`T1610`（Deploy Container，特权容器启动）。容器元数据访问对应的 ATT&CK 归属 **写卡时核对**（上游规则标签为 `T1565`，需按现场 ATT&CK 版本复核）。

规则测试与误报语料核对清单（隔离靶场）：

1. 先核对靶场内核 cgroup 版本、seccomp 状态和运行时版本，确定哪些机制在靶场真实存在。
2. 正样本语料按机制分组：`release_agent` 写、特权容器内 `mount`、非 `CAP_SYS_ADMIN` 容器内 `unshare`、容器访问 `169.254.169.254`。
3. 负样本语料包含 CNI 初始化、合法 CSI 挂载、健康检查容器、SDK 元数据读取和宿主机容器运行时自身调用。
4. 对每条自写规则记录「命中字段、告警级别、排除宏、未覆盖分支」，并与 [容器逃逸检测映射](../容器逃逸/检测映射.md) 对照。
5. 只保存规则文本与脱敏日志字段；不提交二进制样本、真实凭据或靶场抓包原件。

### 4.1 规则测试记录与证据缺口

规则测试只记录脱敏后的规则名、输入条件、命中字段、误报分类与结论，不提交二进制样本、真实凭据或靶场抓包原件。每条规则上线前须回答三个问题：事件源是否在目标节点可用（syscall/eBPF 探针覆盖）、排除宏是否经过资产白名单核对、未命中时能否区分「未发生」与「不可见」。

| 缺口场景 | 可验证结论 | 不可推断结论 |
| --- | --- | --- |
| 仅启用进程启动事件，无 syscall 事件 | 容器内出现了 `mount`/`debugfs` 等进程 | 是否调用 `setns`/`unshare`/`open_write` 系统调用 |
| seccomp 未启用或为 Unconfined | 运行时配置本身允许高风险系统调用 | 攻击者是否实际利用了这些调用 |
| 仅采集容器侧告警，无宿主审计 | 容器内行为线索 | 是否真正触及宿主文件系统或 QMP socket |

## 5. 来源与许可

- 来源：`falcosecurity/rules`、`moby/moby`，原始地址与固定 commit 见 [上游原文/README.md](上游原文/README.md)；库内相对链接见第 1 节。
- 取得时间：2026-12-24；许可：均为 Apache-2.0，原文按各自许可独立保留；正文与第 3 节自写规则样例为库内补写（MIT），原文与补写分开。
- 适用条件：用于授权隔离靶场的规则推导与误报语料核对；证据状态为 `静态摘录`，未加载 Falco/eBPF 探针、未执行逃逸复现、未统计真实误报率。
