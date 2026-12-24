# 容器逃逸机制

本专题梳理 Linux 容器隔离边界的内核与运行时基础（namespace、cgroup v1/v2、Linux capability、seccomp、AppArmor/SELinux、user namespace），重点拆解常见逃逸面（特权容器、危险能力、宿主敏感挂载）以及四个典型运行时/内核漏洞（CVE-2019-5736、CVE-2020-15257、CVE-2022-0492、CVE-2024-21626）的触发条件、源码根因与补丁边界，并给出对应的观测点与检测映射。

全部内容来自公开安全公告与固定提交上游源码（Linux 内核、runc、moby、falcosecurity/rules）的静态阅读与文本拆解。未在本机构建或运行容器逃逸载荷，未对目标宿主或运行时发起实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：namespace 与 cgroup v1/v2 隔离边界、危险能力与宿主挂载逃逸向量、CVE-2019-5736/2020-15257/2022-0492/2024-21626 根因与版本矩阵、Seccomp/MAC/UserNS 加固层及失效条件 |
| [拆解注释/README.md](拆解注释/README.md) | 3 篇逐段源码与配置拆解的对应表与使用说明 |
| [拆解注释/01-runc-启动与FD泄漏防护.md](拆解注释/01-runc-启动与FD泄漏防护.md) | `runc` `libcontainer/standard_init_linux.go` 与 `nsexec.c` 在 `Exec` 前关闭多余文件描述符的边界与 CVE-2024-21626 修复逻辑 |
| [拆解注释/02-linux-cgroup-v1-release_agent权限校验.md](拆解注释/02-linux-cgroup-v1-release_agent权限校验.md) | Linux `kernel/cgroup/cgroup-v1.c` 中 `cgroup_release_agent_write`、`cgroup1_release_agent` 与 CVE-2022-0492 补丁对 `init_user_ns` 的权限校验 |
| [拆解注释/03-moby-默认seccomp配置边界.md](拆解注释/03-moby-默认seccomp配置边界.md) | `moby` `profiles/seccomp/default.json` 默认拒绝策略、按能力放行规则（`CAP_SYS_ADMIN` 等）及 `unshare`/`mount`/`bpf` 拦截边界 |
| [检测映射.md](检测映射.md) | 逃逸向量到 auditd、Falco、eBPF/Tetragon 与 Sigma 的观测映射、覆盖前提、盲区与离线核验清单 |
| [上游原文/README.md](上游原文/README.md) | 4 个上游仓库的地址、固定提交、许可、文件范围与校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 14 个归档上游文件的 SHA-256 清单 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/容器逃逸机制.md) | 已归档来源、仅登记未复制的公开资料、校验结果、未执行声明与已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md)，建立 Linux namespace、cgroup v1/v2、能力集与默认安全配置四层边界的整体模型。
2. 依次对照 [01 runc 拆解](拆解注释/01-runc-启动与FD泄漏防护.md)、[02 Linux cgroup v1 拆解](拆解注释/02-linux-cgroup-v1-release_agent权限校验.md) 与 [03 moby seccomp 拆解](拆解注释/03-moby-默认seccomp配置边界.md)，核对行号与源码实现。
3. 最后读 [检测映射.md](检测映射.md)，结合宿主审计、运行时规则与静态基线检查核对可观测性与盲区。

## 证据状态

- 静态来源：`opencontainers/runc`（提交 `02120488a4c0fc487d1ed2867e901eeed7ce8ecf`）、`torvalds/linux`（提交 `24f6008564183aa120d07c03d9289519c2fe02af`）、`moby/moby`（提交 `49e76d1c56579ef68d44b95a832671783061cae3`）、`falcosecurity/rules`（提交 `e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428`）共 14 个上游原文文件，SHA-256 全部核验一致。
- 源码分析：行号、符号名、权限判定与策略条件均核对自 `上游原文/` 固定提交文件。
- 本机实测：无。未启动容器运行时或执行逃逸命令，未采集实际 auditd/Falco/eBPF 日志。

## 相邻目录

- 相邻专题：[Kubernetes 攻击面](../Kubernetes攻击面/README.md)、[eBPF 监控与内核可见性](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/README.md)
- 已有检测规则：[Falco 容器与主机检测规则](../../../检测响应/容器运行时检测/Falco容器与主机检测规则/README.md)、[Falco 官方手册](../../../检测响应/运行时检测/Falco官方手册/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
