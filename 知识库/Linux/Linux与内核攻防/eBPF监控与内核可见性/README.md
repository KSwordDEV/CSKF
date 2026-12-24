# eBPF 监控与内核可见性

本专题讨论 eBPF 作为内核可见性基础设施的两面：一面是防守方与运行时安全工具用它做进程执行、文件访问、网络与权限变更的观测（kprobe、tracepoint、fentry/fexit、LSM、XDP、socket filter、cgroup 等挂点），另一面是 rootkit 用同一套机制隐藏进程、隐藏 eBPF 对象自身、清除审计日志、改写用户态缓冲区。重点放在 `bpf()` 系统调用与验证器的权限分级、BPF map 与 ring buffer 的数据通路、vmlinux BTF 与 CO-RE 的类型依据，以及这些机制如何被用来“改可见性”。

内容全部来自公开文档、Linux v6.12 内核源码与公开项目源码的静态阅读和源码文本分析。没有编译或加载任何 BPF 程序，没有运行 bad-bpf、nysm、TripleCross、Tetragon 或任何检测/对抗载荷，没有向内核安装 hook 或采集主机事件。核对的是上游文件与 SHA-256，不是运行结果。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：eBPF 程序类型与 hook 点（kprobe/kretprobe、tracepoint/raw tracepoint、fentry/fexit、LSM、XDP、socket filter、cgroup、TC），`bpf()` 系统调用与命令分发、验证器与权限分级（`CAP_BPF`/`CAP_PERFMON`/`CAP_SYS_ADMIN`、BPF token），BPF map 与 ring buffer，vmlinux BTF 与 CO-RE，libbpf/bcc/cilium-ebpf 的装载方式，防守侧运行时监控，rootkit 对抗机理（隐藏进程、隐藏 eBPF 自身、audit 日志清除、`nohide` 概念说明），版本差异与局限 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的对应表与使用说明 |
| [拆解注释/01-linux-bpf系统调用-ringbuf与写用户内存helper.md](拆解注释/01-linux-bpf系统调用-ringbuf与写用户内存helper.md) | 内核 `bpf()` 入口与命令分发、ID 枚举的权限与返回、加载权限分层、验证器权限分水岭、`bpf_probe_write_user` 实现与加载警告、`bpf_override_return`、ring buffer reserve/commit、BPF LSM 白名单与 GPL 门槛 |
| [拆解注释/02-bad-bpf-pidhide-getdents64目录项改写.md](拆解注释/02-bad-bpf-pidhide-getdents64目录项改写.md) | bad-bpf `pidhide`：map 结构、`getdents64` 入口保存与出口遍历、匹配目标 PID 目录项、改写前一项 `d_reclen` 跳过目标；同仓库 `sudoadd`/`exechijack`/`writeblocker` 对照 |
| [拆解注释/03-nysm-隐藏bpf对象-审计日志与pid.md](拆解注释/03-nysm-隐藏bpf对象-审计日志与pid.md) | nysm：隐藏 eBPF 程序/map/link ID、改写 `bpf()` 返回的 `next_id`、`audit_log_end` + `recvfrom` 清审计记录、`alloc_pid`/`getdents64` 隐藏新 PID 与命名空间自豁免、代码本身可见的局限 |
| [拆解注释/04-tetragon-通用kprobe与lsm观测流水线.md](拆解注释/04-tetragon-通用kprobe与lsm观测流水线.md) | Tetragon 通用观测程序：kprobe/LSM/fentry 的 `PROG_ARRAY` tail-call 流水线、段名宏、`raw_tracepoint/sys_execve` 两级 tail call 与限速、参数读取、与恶意用法的对照 |
| [拆解注释/05-triplecross-XDP触发器与execve劫持.md](拆解注释/05-triplecross-XDP触发器与execve劫持.md) | TripleCross：XDP 收包魔术串触发命令、ring buffer 回传用户态、execve 改写 filename 与写用户内存的不可靠性、TC egress 改包 |
| [检测映射.md](检测映射.md) | 机制到观测面总表、auditd `bpf` 与文件/进程/枚举映射、eBPF/LSM/tracefs 挂载位与关联算法、Sigma/YARA/Suricata 规则方向与 ATT&CK 索引、覆盖条件与盲区、隔离验证设计；区分来源报告、源码推理与本机实测（本机无实测） |
| [上游原文/README.md](上游原文/README.md) | 9 个来源的地址、固定提交、许可、选取与排除范围、校验方式、引用格式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 82 个归档上游文件的 SHA-256，按 `上游原文/` 相对路径列出 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/eBPF监控与内核可见性.md) | 已归档来源表、仅登记未复制的文章/工具、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 的程序类型与 hook 点、`bpf()` 系统调用与验证器两节，建立共同前提：一个 eBPF 程序能挂在哪里、能调用哪些 helper，由程序类型、验证器规则与加载者的能力位共同决定。
2. 读 ring buffer、BTF/CO-RE 与装载库三节，再看 [01 注释](拆解注释/01-linux-bpf系统调用-ringbuf与写用户内存helper.md)，把 `bpf_probe_write_user`、`bpf_override_return`、`bpf_obj_get_next_id`、`bpf_ringbuf_output` 对应到内核实现与加载时的权限/警告。
3. 读 [02 注释](拆解注释/02-bad-bpf-pidhide-getdents64目录项改写.md) 与 [03 注释](拆解注释/03-nysm-隐藏bpf对象-审计日志与pid.md)，理解“改写用户态缓冲区”怎样让目录枚举结果与内核真实状态脱节，以及 eBPF 对象自身的枚举如何被隐藏。
4. 读 [04 注释](拆解注释/04-tetragon-通用kprobe与lsm观测流水线.md) 与 [05 注释](拆解注释/05-triplecross-XDP触发器与execve劫持.md)，对比防守框架与 rootkit 在 kprobe/LSM/fentry/tail call/ring buffer 上的同源用法，以及 XDP/TC 数据面这一独立于 syscall 的挂点。
5. 最后读 [检测映射.md](检测映射.md)。先看“来源报告/预期推理/本机实测”的标签，再按观测面设计隔离验证；需要核对原文时从 [上游原文/README.md](上游原文/README.md) 进入，按 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验。

## 证据状态

- 静态来源：Linux v6.12（固定提交 `adc218676eef25575469234709c2d87185ca223a`）的 eBPF 相关 UAPI 头、内核源码、文档与示例，libbpf、bcc、cilium/ebpf、Tetragon、falco-rules、bad-bpf、nysm、TripleCross 的选定源码、规则与许可文件。行号均相对 `上游原文/` 中的固定提交文件。
- 源码分析：机制文与拆解注释中的调用链、结构字段、权限判断与代码片段均来自上述文件；隐藏效果、检测规则方向与盲区判断属于对源码的静态推演，未经过编译、加载或运行验证。
- 本机实测：无。未在目标内核核对 `unprivileged_bpf_disabled`、`CONFIG_BPF_KPROBE_OVERRIDE`、`CONFIG_BPF_LSM`、`/sys/kernel/btf/vmlinux`、`CONFIG_AUDIT`、`/sys/kernel/security/lsm`，未采集 auditd/eBPF/内核日志，`检测映射.md` 中的字段名、命令号与验证步骤为公开资料与源码推理结果，部署前需在目标环境确认。
- 已知缺口：任务书提及的“nohide”未找到同名公开 eBPF 项目，正文按“不隐藏名单/反隐藏”概念说明并标注待核实；未归档任何实机样本、BPF 目标文件或运行日志。

## 来源与许可摘要

- Linux 内核（v6.12，提交 `adc218676eef25575469234709c2d87185ca223a`）：所存内核 `.c` 文件为 GPL-2.0-only，UAPI 头为 GPL-2.0 WITH Linux-syscall-note；保留 `COPYING`、`LICENSES/preferred/GPL-2.0` 与 `Linux-syscall-note`；归档 18 个文件（含 3 个许可文件）。取得日期 2026-12-20。
- libbpf（提交 `cd87fc1534600d92aaaad4b8bc086d0b3b2da4f5`）：`LICENSE` 为 `LGPL-2.1-only OR BSD-2-Clause`，随附 `LICENSE.BSD-2-Clause`；归档 `bpf_helpers.h`、`bpf_core_read.h`、`bpf_tracing.h`、`libbpf.h` 等 6 个文件。取得日期 2026-12-20。
- bcc（提交 `f6b1a9e30d72aa0d7d799e21cf897f0dda095fc6`）：Apache-2.0；归档 `execsnoop`、`opensnoop` 的 libbpf-tools 版与 Python 版共 7 个文件。取得日期 2026-12-20。
- cilium/ebpf（提交 `6f2b5e5684f9880e126794b93a59eb275e1d77c0`）：MIT；归档 `map.go`、`prog.go`、`info.go`、`types.go`、`link/*.go`、`ringbuf/*.go` 等 14 个文件。取得日期 2026-12-20。
- Tetragon（提交 `844c66e5e097a2b1410d0a9cf0ff138e3deeb06f`）：仓库 Apache-2.0，所存 BPF 文件头 `GPL-2.0-only OR BSD-2-Clause`；归档 `bpf/process/` 的 7 个文件。取得日期 2026-12-20。
- falco-rules（提交 `e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428`）：Apache-2.0；归档 `LICENSE`、`README.md`、`rules/falco_rules.yaml` 共 3 个文件。取得日期 2026-12-20。
- bad-bpf（提交 `0fd3cd0bd4f3c1e6488a63d1e273bb7c36fa58d7`）：BSD-3-Clause（`LICENSE`），BPF 源文件头 `GPL-2.0 OR BSD-3-Clause`；归档 10 个文件。取得日期 2026-12-20。
- nysm（提交 `be3971ba1d32e2110af95d47286cdc016c27fe64`）：Apache-2.0；归档 `README.md`、`src/nysm.bpf.c`、`src/nysm.c` 等 4 个文件。取得日期 2026-12-20。
- TripleCross（提交 `d825d4c8c0575ad1cc9e23beab8b2e466a385fab`）：GPL-3.0；归档 `README.md`、`src/ebpf/` 与 `src/user/kit.c` 等 13 个文件。取得日期 2026-12-20。
- 更完整的发布者、选定/排除范围与校验记录见 [上游原文/README.md](上游原文/README.md) 和 [来源说明](../../../参考资料/来源说明/红队与对抗/eBPF监控与内核可见性.md)。本专题补写文字按项目约定采用 MIT；上游原文保持原样，未改动。

## 相邻目录

- 上级导航：[Linux 方向总目录](../../README.md)（原标签“红队与对抗”有误，该路径实际指向 `知识库/Linux/README.md`，R-AUDIT-64 更正）；本专题所属目录：[Linux与内核攻防](../README.md)
- 相邻专题：[Linux 进程注入与内存执行](../Linux进程注入与内存执行/README.md)（同为内核/用户态可见性与执行路径，可对照“用户态写入 vs 内核侧事件”的分层）
- 检测专题：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)
- 检测规则与日志入口：[检测响应](../../../检测响应/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[审计日志](../../../检测响应/审计日志/README.md)、[运行时检测](../../../检测响应/运行时检测/README.md)、[容器运行时检测](../../../检测响应/容器运行时检测/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
