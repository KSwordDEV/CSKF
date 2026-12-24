# Windows 容器隔离与逃逸面（R-AUDIT-30）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 88 行「Windows 容器隔离与逃逸面」，补齐容器基础镜像与隔离模式、宿主/容器权限边界、命名管道/挂载/网络暴露、版本与逃逸条件。本文按 HCS（Host Compute Service）schema 原文拆机制，并给出检测观测与核对清单；上游原文归档在 [上游原文/README.md](上游原文/README.md)，逐文件哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**静态摘录**。仅根据固定提交的 HCS schema 定义与注释摘录字段和权限边界；未启动 Windows 容器、未编译或运行 hcsshim、未做逃逸验证，涉及具体内核版本、补丁号与可用逃逸链的结论一律标「写卡时核对」。

## 1. 范围与隔离模式

Windows 容器的隔离强度由 HCS `IsolationType` 与运行时配置共同决定，基础镜像决定用户态文件与默认账号，但不决定隔离边界本身：

| 模式 | 边界载体 | 宿主命名空间共享 | 典型权限边界 | 证据口径 |
| --- | --- | --- | --- | --- |
| Process（进程隔离） | 宿主内核 + Job Object / 命名空间 / 过滤驱动 | 共享宿主内核 | 容器进程在宿主内核上由 HCS 限制，挂载与管道由 `MappedDirectories`/`MappedPipes` 决定 | 字段见 2.1–2.5；具体版本与限制项「写卡时核对」 |
| Hyper-V（虚拟机隔离） | 轻量级 Utility VM + VTL/内核边界 | 独立内核 | 通过 HvSocket 与宿主通信，内核态逃逸面与普通 VM 不同 | `IsolationSettings`/`HvSocket` 见 2.1、2.3；版本条件「写卡时核对」 |
| HostProcess | 共享宿主命名空间的高权限 Windows 容器 | 共享宿主命名空间与卷 | `IsolationTypeHostProcess` 明示为 privileged 且共享宿主命名空间，`PrivilegedContainerRootPath` 改变根路径 | 2.1、2.2 有原文依据；管理面加固「写卡时核对」 |

容器基础镜像（Server Core / Nano Server / Windows 镜像标签）与宿主版本必须兼容；镜像自带的服务账号、内置管理员 SID 与默认能力位会影响容器内权限起点，具体标签与宿主版本匹配表「写卡时核对」。

## 2. 机制与材料拆解

### 2.1 隔离模式与 HostProcess 边界

上游 [container.go](上游原文/hcsshim/internal/hcs/schema2/container.go) 第 12–19 行定义隔离类型并给出 HostProcess 的直接说明：

> `// IsolationType describes the isolation mode of a container.`
> `type IsolationType string`
> `// IsolationTypeHostProcess is a privileged (Windows) HostProcess`
> `// container that shares the host namespace.`
> `IsolationTypeHostProcess IsolationType = "HostProcess"`

同文件第 21–46 行的 `Container` 结构体列出全部宿主/容器边界配置入口：`GuestOs`、`Storage`、`MappedDirectories`、`MappedPipes`、`Memory`、`Processor`、`Networking`、`HvSocket`、`ContainerCredentialGuard`、`RegistryChanges`、`AssignedDevices`、`AdditionalDeviceNamespace`、`IsolationType`。审查容器配置时，这 13 个字段即宿主暴露面清单；`IsolationType` 为空或非 `HostProcess` 时不能仅凭镜像名称推断隔离强度，须结合运行时实际 HCS 文档核对。

### 2.2 挂载与宿主路径暴露

上游 [mapped_directory.go](上游原文/hcsshim/internal/hcs/schema2/mapped_directory.go) 第 11–17 行：

> `type MappedDirectory struct {`
> `    HostPath string \`json:"HostPath,omitempty"\``
> `    HostPathType string \`json:"HostPathType,omitempty"\``
> `    ContainerPath string \`json:"ContainerPath,omitempty"\``
> `    ReadOnly bool \`json:"ReadOnly,omitempty"\``
> `}`

`ReadOnly` 为布尔值，缺省（未设置）即不保证只读；`HostPath` 指向宿主目录或卷，若指向 `C:\`、命名管道根目录或 Docker 套接字所在目录，等于把宿主文件系统/管理面移入容器。上游 [storage.go](上游原文/hcsshim/internal/hcs/schema2/storage.go) 第 11–24 行说明分层存储与特权根路径：

> `// List of layers that describe the parent hierarchy for a container's storage.`
> `// Path that points to the scratch space of a container ...`
> `// Path to the root of the container's filesystem. This is useful in case of HostProcess containers where the container rootfs is different from C:\.`
> `PrivilegedContainerRootPath string \`json:"PrivilegedContainerRootPath,omitempty"\``

因此审计项应同时覆盖 `MappedDirectories[].HostPath` / `ReadOnly` 与 `Storage.PrivilegedContainerRootPath`，而不是只看容器内挂载点。

### 2.3 命名管道与 HvSocket 暴露

上游 [mapped_pipe.go](上游原文/hcsshim/internal/hcs/schema2/mapped_pipe.go) 第 11–15 行：

> `type MappedPipe struct {`
> `    ContainerPipeName string \`json:"ContainerPipeName,omitempty"\``
> `    HostPath string \`json:"HostPath,omitempty"\``
> `    HostPathType string \`json:"HostPathType,omitempty"\``
> `}`

`MappedPipes` 没有 `ReadOnly` 字段，容器侧一经映射即获得对宿主命名管道的双向读写能力；映射 Docker/LCOW 管理管道、LSASS 或 SCM 相关管道会把宿主服务管理面暴露给容器。Hyper-V 隔离下 `Container.HvSocket` 与 `ContainerCredentialGuard` 是与宿主通信及凭据保护的独立字段（见 2.1 `container.go` 第 36、38 行），其启用条件与版本前提「写卡时核对」。

### 2.4 网络命名空间与端口暴露

上游 [networking.go](上游原文/hcsshim/internal/hcs/schema2/networking.go) 第 11–18 行：

> `type Networking struct {`
> `    AllowUnqualifiedDnsQuery bool \`json:"AllowUnqualifiedDnsQuery,omitempty"\``
> `    DnsSearchList string \`json:"DnsSearchList,omitempty"\``
> `    NetworkSharedContainerName string \`json:"NetworkSharedContainerName,omitempty"\``
> `    Namespace string \`json:"Namespace,omitempty"\``
> `    NetworkAdapters []string \`json:"NetworkAdapters,omitempty"\``
> `}`

`NetworkSharedContainerName` 表示复用另一容器的网络命名空间，`Namespace` 指定网络命名空间，`NetworkAdapters` 列出绑定适配器；host 网络模式或共享命名空间会让容器直接监听宿主端口并接触宿主网络邻居。`AllowUnqualifiedDnsQuery` 与 `DnsSearchList` 影响非限定名解析路径，影响 NETBIOS/DNS 搜索顺序与名称解析暴露面。

### 2.5 进程令牌与凭据保护

上游 [process_parameters.go](上游原文/hcsshim/internal/hcs/schema2/process_parameters.go) 第 11–37 行：

> `User string \`json:"User,omitempty"\``
> `// if set, will run as low-privilege process`
> `RestrictedToken bool \`json:"RestrictedToken,omitempty"\``
> `// if set, find an existing session for the user and create the process in it`
> `UseExistingLogin bool \`json:"UseExistingLogin,omitempty"\``

`RestrictedToken` 未设置时进程不按低权限令牌运行；`UseExistingLogin` 会复用已有登录会话，影响交互式桌面与会话隔离。`ContainerCredentialGuard` 字段（`container.go` 第 38 行）对应容器侧凭据保护状态，具体启用条件与宿主版本依赖「写卡时核对」。

### 2.6 版本与逃逸条件核对项

| 核对项 | 应核对内容 | 本批证据 |
| --- | --- | --- |
| 宿主与镜像版本 | 宿主 Windows Server/Windows 10/11 构建号、容器基础镜像标签、运行时的匹配矩阵 | 写卡时核对 |
| 进程隔离已知逃逸 | 特定构建号上的特权文件/管道/令牌缺陷与对应 KB 补丁 | 写卡时核对 |
| Hyper-V 隔离边界 | Utility VM 版本、VTL 与 HvSocket 权限配置 | 写卡时核对 |
| HostProcess 授权 | 仅允许受控管理 Pod/DaemonSet 使用，禁止普通业务工作负载 | 写卡时核对 |
| 授权范围 | 仅在隔离授权靶场/自备 Windows 测试主机上验证配置与日志；不对真实第三方部署执行逃逸步骤 | 静态摘录 |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 创建 HostProcess 或特权容器 | Sysmon EID 1（`Image`、`CommandLine`）、HCS/containerd 运行时日志中 `IsolationType=HostProcess`、`PrivilegedContainerRootPath`；Windows Event Log `Microsoft-Windows-Containers` / `Docker` 服务日志 | 合法 K8s Windows 节点 DaemonSet（如 CNI、节点代理）也使用 HostProcess；须按镜像与账号基线白名单 | 写卡时核对 |
| 宿主路径写入挂载 | `MappedDirectories[].HostPath` 与 `ReadOnly=false`；Sysmon EID 11（FileCreate）在宿主敏感目录出现容器进程创建的文件；进程树关联 `vmcompute`/`conhost`/`w3wp` 等宿主侧容器运行时子进程 | 构建流水线、CI 挂载工作区与日志卷属正常只读/可写挂载，需按路径白名单排除 | 写卡时核对 |
| 宿主命名管道暴露 | `MappedPipes[].HostPath`；Sysmon EID 17/18（PipeCreated / PipeConnected）中非系统进程连接管理管道；`\\.\pipe\` 访问审计 | 容器运行时自身创建的 stdio/日志管道为常态；关注 `HostPath` 指向管理类管道的新增映射 | 写卡时核对 |
| 网络命名空间共享/宿主网络 | `Networking.NetworkSharedContainerName`、`NetworkAdapters`、`Namespace`；Windows Firewall 与主机端口监听清单中容器进程对应 `ProcessId` | 使用 host-network 的监控代理与负载均衡组件会大量出现，需资产基线 | 写卡时核对 |
| 低权限令牌未启用 | `ProcessParameters.RestrictedToken=false`、`UseExistingLogin=true`；宿主侧进程令牌完整性级别与 SID 审计 | 某些服务容器需特定登录会话；按服务账号基线核对 | 写卡时核对 |

核对清单（逐条在隔离靶场/资产清单上确认，不执行攻击步骤）：

- [ ] 列出所有运行中容器的 `IsolationType`、`MappedDirectories`、`MappedPipes`、`Networking`、`Storage.PrivilegedContainerRootPath`，确认无未授权宿主根目录挂载与只读位缺失。
- [ ] 核对 `MappedPipes` 中是否存在管理类宿主管道映射，并与容器工作负载清单逐项对应。
- [ ] 核对 `NetworkSharedContainerName` 与 `NetworkAdapters`，确认共享宿主网络的容器属于白名单。
- [ ] 核对基础镜像来源、签名与宿主构建号，补丁状态按厂商公告逐版本确认。
- [ ] 确认 Sysmon EID 1/11/17/18 与容器运行时日志已开启，且容器进程可归因到宿主进程树。

## 4. 来源与许可

- 来源项目：`microsoft/hcsshim`（HCS API schema 定义），<https://github.com/microsoft/hcsshim>，固定提交 `0004f18842477b9473514005ea727e3306746806`；取得时间 2026-12-24；许可 MIT（`LICENSE`，Copyright (c) 2015 Microsoft）；库内原文 [上游原文/hcsshim/](上游原文/hcsshim/)。
- 适用条件：仅作 Windows 容器隔离字段与权限边界的静态阅读与配置核对；版本矩阵、已知逃逸条件与 ATT&CK ID 未在本批确认，写卡时按现场版本与厂商公告核对。上游原文按 MIT 许可原样保留，本文中文补写为项目原创、采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：**静态摘录**（无实机容器运行、无逃逸验证输出）。
