# eBPF 监控与内核可见性：来源说明

本说明对应专题 [eBPF 监控与内核可见性](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/README.md)。归档日期统一记为 **2026-12-20**，本说明整理日期为 **2026-12-21**。保存内容全部是公开源码、文档、规则与许可文本，以及本库补写说明；未保存真实凭据、个人数据或任何恶意载荷二进制。这是静态资料归档，未编译、加载或运行上游项目、示例、测试和检测规则。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定提交 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | --- |
| Linux kernel project（Linus Torvalds 维护） | <https://github.com/torvalds/linux> | `adc218676eef25575469234709c2d87185ca223a`（v6.12） | 仓库 `COPYING` 声明 GPL-2.0 WITH Linux-syscall-note；归档的 `kernel/bpf/*.c`、`kernel/trace/bpf_trace.c` 头标 SPDX `GPL-2.0-only`，`include/uapi/linux/{bpf,bpf_common}.h` 头标 `GPL-2.0 WITH Linux-syscall-note`，`include/linux/bpf.h` 为 `GPL-2.0-only`；随附 `COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note` | 18 |
| libbpf project | <https://github.com/libbpf/libbpf> | `cd87fc1534600d92aaaad4b8bc086d0b3b2da4f5` | `LICENSE` 文本为 `LGPL-2.1-only OR BSD-2-Clause`，随附 `LICENSE.BSD-2-Clause` 全文 | 6 |
| iovisor / BCC | <https://github.com/iovisor/bcc> | `f6b1a9e30d72aa0d7d799e21cf897f0dda095fc6` | Apache-2.0（`LICENSE.txt`） | 7 |
| cilium/ebpf | <https://github.com/cilium/ebpf> | `6f2b5e5684f9880e126794b93a59eb275e1d77c0` | MIT（`LICENSE`） | 14 |
| cilium / Tetragon | <https://github.com/cilium/tetragon> | `844c66e5e097a2b1410d0a9cf0ff138e3deeb06f` | 仓库 Apache-2.0（`LICENSE`）；所存 BPF 文件头 `SPDX-License-Identifier: (GPL-2.0-only OR BSD-2-Clause)` | 7 |
| falcosecurity/rules | <https://github.com/falcosecurity/rules> | `e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428` | Apache-2.0（`LICENSE`） | 3 |
| pathtofile / bad-bpf | <https://github.com/pathtofile/bad-bpf> | `0fd3cd0bd4f3c1e6488a63d1e273bb7c36fa58d7` | 仓库 BSD-3-Clause（`LICENSE`，Copyright (c) 2020, Andrii Nakryiko）；BPF 源文件头 `GPL-2.0 OR BSD-3-Clause` | 10 |
| eeriedusk / nysm | <https://github.com/eeriedusk/nysm> | `be3971ba1d32e2110af95d47286cdc016c27fe64` | Apache-2.0（`LICENSE`） | 4 |
| h3xduck / TripleCross | <https://github.com/h3xduck/TripleCross> | `d825d4c8c0575ad1cc9e23beab8b2e466a385fab` | GPL-3.0（`LICENSE` 为 GPLv3 全文） | 13 |

合计 82 个文件。归档后以 `git ls-remote <repo> HEAD` 复核：libbpf、bcc、cilium/ebpf、Tetragon、falco-rules、bad-bpf、nysm、TripleCross 当前 `HEAD` 与固定提交一致；Linux 当前 `HEAD` 为 `87b69755cfd30f028f8f8822a7f1ea88036f7d88`，已前进。文中的提交、行号和固定引用一律按上表，不随当前 `HEAD` 改写。

## 2. 仅登记、未复制的公开资料

下列资料用于核对 eBPF rootkit 的公开分析、检测规则与机理说明，未保存全文（仅为网页/文章/仓库链接与要点），不属于归档范围，也不能按本库许可再分发：

- rootkits.dev — eBPF rootkits 技术页：<https://www.rootkits.dev/en/techniques/ebpf-rootkits>。要点：`tracepoint` 与 `kretprobe` 改写 `getdents64` 与 `bpf()` 返回值隐藏进程和程序，XDP/TC 收包触发，audit `type=BPF` 记录与内核 `bpf_probe_write_user` 警告行，`bpftool`/`/proc/<pid>/fd` 的 `anon_inode:bpf-prog` 与 `Volatility3 linux.ebpf` 等取证入口。
- Synacktiv — LinkPro eBPF rootkit 分析：<https://www.synacktiv.com/en/publications/linkpro-ebpf-rootkit-analysis>。要点：`Hide` 模块用 `getdents` tracepoint 与 `sys_bpf` kretprobe、`Knock` 模块用 XDP/TC、`/etc/systemd/system/` 单元持久化与 `ld.so.preload` 回退。
- Elastic Security Labs — Linux rootkits 系列：<https://www.elastic.co/security-labs/linux-rootkits-1-hooked-on-linux> 与 <https://www.elastic.co/security-labs/linux-rootkits-2-caught-in-the-act>。要点：`bpf_probe_write_user` 行为型检测思路与对 boopkit、nysm 一类样本的观测。
- Bee Friedman（bfengj）— eBPFeXPLOIT：<https://github.com/bfengj/eBPFeXPLOIT>。要点：隐藏 eBPF 程序对象的实验代码，用作 nysm 的对照来源。
- mathscantor — eBPF malware techniques（Part 3 隐藏 BPF 痕迹、Part 4 隐藏进程）：<https://mathscantor.github.io/posts/ebpf-malware-techniques/ebpf-malware-techniques-part-3-hiding-bpf-traces/> 与 <https://mathscantor.github.io/posts/ebpf-malware-techniques/ebpf-malware-techniques-part-4-hiding-processes/>。要点：隐藏 eBPF 对象与进程的手法和检测思路。
- 火绒安全 — eBPF Rootkit 分析报告：<https://www.huorong.cn/document/tech/vir_report/2027>。要点：样本使用多个 tracepoint 程序与多个 map 的公开描述。
- Gui774ume/ebpfkit：<https://github.com/Gui774ume/ebpfkit>（HEAD `5727985eab7eca7255ca5cb7c74133c0074e3324`）及其监控项目 <https://github.com/Gui774ume/ebpfkit-monitor>（HEAD `d5876ce2085d8f61da035b6321757923276445e5`）。仅登记，未归档，未核实许可与文件范围，正文未引用其代码行号。

任务书提及的 “nohide” 未检索到同名公开 eBPF 项目（GitHub 仓库搜索、代码搜索与对已归档 bad-bpf/nysm/TripleCross/Tetragon 源码的关键字检索均无结果）；专题按“不隐藏名单/反隐藏”概念处理并标注待核实，见 [检测映射](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/检测映射.md) 第 6 节。

## 3. 取得方式与选定范围

从上述 GitHub 仓库按固定提交经 `raw.githubusercontent.com` 取得文本文件，经本地代理 `http://127.0.0.1:17897`；按 [上游原文/README.md](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/上游原文/README.md) 的目录结构保存。未对上游运行脚本、构建、测试或应用补丁。选取原则：

- **Linux 内核**：选取 `include/uapi/linux/{bpf,bpf_common}.h`、`include/linux/bpf.h`、`kernel/bpf/{syscall,verifier,ringbuf,arraymap,bpf_lsm}.c`、`kernel/trace/bpf_trace.c`、`Documentation/bpf/{index,ringbuf,btf,verifier}.rst`、`samples/bpf/trace_output{,_user}.c` 及 3 个许可文件。用于核对 `bpf()` 命令、程序/map 类型、helper 编号与文档注释、验证器入口与权限分级、ring buffer 与 array map 实现、BPF LSM hook 表、`bpf_probe_write_user` 与 `bpf_override_return` 实现。排除完整内核树、其他架构、测试与未引用的子系统。
- **libbpf**：保存 `LICENSE`、`LICENSE.BSD-2-Clause` 与 `src/{bpf_helpers.h,bpf_core_read.h,bpf_tracing.h,libbpf.h}`。用于核对 `SEC()`、map 定义宏、CO-RE 读取宏、寄存器宏与用户态 API 声明；其余源文件与构建产物排除。
- **bcc**：保存 `LICENSE.txt`、`libbpf-tools/{execsnoop,opensnoop}.{bpf.c,c}`、`tools/{execsnoop,opensnoop}.py`。用于核对 tracepoint/kprobe 挂载与事件输出写法；其余工具排除。
- **cilium/ebpf**：保存 `LICENSE`、`map.go`、`prog.go`、`info.go`、`types.go`、`link/{link,kprobe,tracepoint,tracing,cgroup,xdp,socket_filter}.go`、`ringbuf/{ring,reader}.go`。用于核对加载库的 `MapSpec`/`ProgramSpec`、各类 `link` 附件与 ring buffer 读取实现；其余文件排除。
- **Tetragon**：保存 `LICENSE` 与 `bpf/process/{bpf_generic_kprobe.c,bpf_generic_lsm_core.c,bpf_generic_tracepoint.c,bpf_generic_fentry.c,bpf_execve_event.c,bpf_process_event.h}`。用于核对防守侧通用 kprobe/LSM/fentry 流水线与事件入口；用户态 Go 代码与构建文件排除。
- **falco-rules**：保存 `LICENSE`、`README.md`、`rules/falco_rules.yaml`。用于规则面与字段对照；该文件中没有 bpf 专属规则。
- **bad-bpf**：保存 `LICENSE`、`README.md`、`src/{common.h,common_um.h,pidhide.bpf.c,pidhide.c,exechijack.bpf.c,sudoadd.bpf.c,textreplace.bpf.c,writeblocker.bpf.c}`。用于 `getdents64` 目录项改写与相邻隐藏/劫持机制；其余示例排除。
- **nysm**：保存 `LICENSE`、`README.md`、`src/nysm.bpf.c`、`src/nysm.c`。用于隐藏 eBPF 对象、audit 记录、PID 与 socket 的完整 BPF 侧实现；构建与用户态其余文件排除。
- **TripleCross**：保存 `LICENSE`、`README.md`、`src/ebpf/kit.bpf.c`、`src/ebpf/include/bpf/{defs,exec,fs,injection,sched}.h`、`src/ebpf/include/bpf/tc.c`、`src/ebpf/include/xdp/backdoor.h`、`src/common/{constants.h,map_common.h}`、`src/user/kit.c`。用于 XDP/TC 数据面触发与 execve 劫持；其余目录、脚本与二进制排除。

## 4. 许可与分发边界

所有归档原文保留原有版权声明与许可文件，本库未改写上游文本。GPL 系列内核源码按文件头及随附 `COPYING`/`GPL-2.0`/`Linux-syscall-note` 使用；TripleCross 为 GPL-3.0，保留全文；bad-bpf 仓库为 BSD-3-Clause、BPF 文件头为 `GPL-2.0 OR BSD-3-Clause` 双许可，保留 `LICENSE` 与文件头；libbpf 为 `LGPL-2.1-only OR BSD-2-Clause` 双许可，保留两段文本；Tetragon BPF 文件为 `GPL-2.0-only OR BSD-2-Clause`，仓库许可为 Apache-2.0；其余（bcc、cilium/ebpf、falco-rules、nysm）分别为 Apache-2.0 或 MIT。知识库新增的中文说明和整理结构按项目约定采用 MIT。

## 5. 校验清单

目标目录 [上游原文/SHA256SUMS.txt](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/上游原文/SHA256SUMS.txt) 共 82 条，逐项覆盖 9 个来源目录的全部归档文件（linux 18、libbpf 6、bcc 7、cilium-ebpf 14、tetragon 7、falco-rules 3、bad-bpf 10、nysm 4、triplecross 13）。归档时用 Python 按清单重算 SHA-256，82 条全部一致、无缺失文件。清单不包含专题派生文档、`上游原文/README.md` 与 `SHA256SUMS.txt` 自身。校验方式：在 `上游原文/` 下执行 `sha256sum -c SHA256SUMS.txt`（Windows 环境可用 `python -c` 按清单重算比对）。

## 6. 未执行声明

未编译任何 BPF C 代码或 Go/Rust 程序；未加载任何 BPF 程序、map 或 link 到内核；未运行 bad-bpf、nysm、TripleCross、Tetragon、Falco 或 bcc 工具；未在目标主机核对 `kernel.unprivileged_bpf_disabled`、`CONFIG_BPF_KPROBE_OVERRIDE`、`CONFIG_BPF_LSM`、`/sys/kernel/btf/vmlinux`、`/sys/kernel/security/lsm`、`CONFIG_AUDIT` 与内核日志；未采集 auditd/eBPF/内核/网络日志。机制推导见 [机制与源码拆解](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/机制与源码拆解.md)，观测点与规则方向见 [检测映射](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/检测映射.md)。

## 7. 已知缺口

- “nohide” 未找到同名公开项目，按概念说明处理，正文标注待核实。
- falco-rules 归档版本（`rules/falco_rules.yaml`）中没有 bpf 专属规则，检测规则方向中的 bpf 相关部分来自内核审计与公共资料推理，未落到 Falco 规则文本。
- 未归档完整内核树、完整 libbpf/bcc/cilium-ebpf 源码、Falco 引擎或 Tetragon 用户态代码；验证器细节（如 `check_mem_access` 的具体分支）仅引用专题列出的一小部分行段，其余需回到固定提交的完整文件核对。
- 未做本机实测；`检测映射.md` 中的 audit 记录号、字段名、Sigma/YARA 方向与验证步骤须在隔离环境确认。
- 仅登记未复制的文章与 ebpfkit 仓库未保存全文，链接可能随上游变动。
