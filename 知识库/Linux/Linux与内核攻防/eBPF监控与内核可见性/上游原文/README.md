# 上游原文归档说明

本目录保存 eBPF 监控与内核可见性专题静态拆解所依据的公开原文。取得日期均为 **2026-12-20**。各来源按固定提交选取与专题直接相关的源码、头文件、文档、规则与许可文本，不复制构建产物、二进制或 `.git`。原文保持上游内容，不在此改写；中文解释另见专题的 `机制与源码拆解.md` 与 `拆解注释/`。

## 1. 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可（依据） | 选取范围 |
| --- | --- | --- | --- | --- |
| `linux/` | Linux kernel / <https://github.com/torvalds/linux> | `adc218676eef25575469234709c2d87185ca223a`（v6.12） | 仓库 COPYING 声明 GPL-2.0 WITH Linux-syscall-note；所存内核 `.c` 文件为 GPL-2.0-only，UAPI 头为 GPL-2.0 WITH Linux-syscall-note；随附 `COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note` | `include/uapi/linux/bpf.h`、`include/uapi/linux/bpf_common.h`、`include/linux/bpf.h`、`kernel/bpf/syscall.c`、`kernel/bpf/verifier.c`、`kernel/bpf/ringbuf.c`、`kernel/bpf/arraymap.c`、`kernel/bpf/bpf_lsm.c`、`kernel/trace/bpf_trace.c`、`Documentation/bpf/index.rst`、`ringbuf.rst`、`btf.rst`、`verifier.rst`、`samples/bpf/trace_output.bpf.c`、`trace_output_user.c` 及 3 个许可文件 |
| `libbpf/` | libbpf / <https://github.com/libbpf/libbpf> | `cd87fc1534600d92aaaad4b8bc086d0b3b2da4f5` | `LICENSE` 文本为 `LGPL-2.1-only OR BSD-2-Clause`（依据该文件与 `LICENSE.BSD-2-Clause` 全文） | `LICENSE`、`LICENSE.BSD-2-Clause`、`src/bpf_helpers.h`、`src/bpf_core_read.h`、`src/bpf_tracing.h`、`src/libbpf.h` |
| `bcc/` | iovisor/bcc / <https://github.com/iovisor/bcc> | `f6b1a9e30d72aa0d7d799e21cf897f0dda095fc6` | Apache-2.0（`LICENSE.txt`） | `LICENSE.txt`、`libbpf-tools/execsnoop.bpf.c`、`execsnoop.c`、`opensnoop.bpf.c`、`opensnoop.c`、`tools/execsnoop.py`、`tools/opensnoop.py` |
| `cilium-ebpf/` | cilium/ebpf / <https://github.com/cilium/ebpf> | `6f2b5e5684f9880e126794b93a59eb275e1d77c0` | MIT（`LICENSE`） | `LICENSE`、`map.go`、`prog.go`、`info.go`、`types.go`、`link/{link,kprobe,tracepoint,tracing,cgroup,xdp,socket_filter}.go`、`ringbuf/{ring,reader}.go` |
| `tetragon/` | cilium/tetragon / <https://github.com/cilium/tetragon> | `844c66e5e097a2b1410d0a9cf0ff138e3deeb06f` | 仓库 Apache-2.0（`LICENSE`）；所存 BPF 文件头 `SPDX-License-Identifier: (GPL-2.0-only OR BSD-2-Clause)` | `LICENSE`、`bpf/process/bpf_generic_kprobe.c`、`bpf_generic_lsm_core.c`、`bpf_generic_tracepoint.c`、`bpf_generic_fentry.c`、`bpf_execve_event.c`、`bpf_process_event.h` |
| `falco-rules/` | falcosecurity/rules / <https://github.com/falcosecurity/rules> | `e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428` | Apache-2.0（`LICENSE`） | `LICENSE`、`README.md`、`rules/falco_rules.yaml` |
| `bad-bpf/` | pathtofile/bad-bpf / <https://github.com/pathtofile/bad-bpf> | `0fd3cd0bd4f3c1e6488a63d1e273bb7c36fa58d7` | 仓库 BSD-3-Clause（`LICENSE`，Copyright (c) 2020, Andrii Nakryiko）；BPF 源文件头 `SPDX-License-Identifier: GPL-2.0 OR BSD-3-Clause` | `LICENSE`、`README.md`、`src/{common.h,common_um.h,pidhide.bpf.c,pidhide.c,exechijack.bpf.c,sudoadd.bpf.c,textreplace.bpf.c,writeblocker.bpf.c}` |
| `nysm/` | eeriedusk/nysm / <https://github.com/eeriedusk/nysm> | `be3971ba1d32e2110af95d47286cdc016c27fe64` | Apache-2.0（`LICENSE`） | `LICENSE`、`README.md`、`src/nysm.bpf.c`、`src/nysm.c` |
| `triplecross/` | h3xduck/TripleCross / <https://github.com/h3xduck/TripleCross> | `d825d4c8c0575ad1cc9e23beab8b2e466a385fab` | GPL-3.0（`LICENSE` 为 GPLv3 全文） | `LICENSE`、`README.md`、`src/ebpf/kit.bpf.c`、`src/ebpf/include/bpf/{defs,exec,fs,injection,sched}.h`、`src/ebpf/include/bpf/tc.c`、`src/ebpf/include/xdp/backdoor.h`、`src/common/{constants.h,map_common.h}`、`src/user/kit.c` |

提交均为取得时上游仓库的固定引用；上游 `HEAD` 在之后可能前进，复现时按上表提交而不是按当前 `HEAD`。

## 2. 目录与文件

- `linux/`：eBPF 的 UAPI 定义（`bpf()` 命令、程序类型、map 类型、helper 编号与文档注释）、内核侧 `struct bpf_map`/`struct bpf_prog`/`struct bpf_prog_aux`、`bpf()` 系统调用分发与对象查找、验证器入口与权限分级、ring buffer 实现、array map 实现、BPF LSM hook 表与校验、`bpf_probe_write_user` 与 `bpf_override_return` 实现，`Documentation/bpf/` 的三篇说明与 `samples/bpf` 的最小示例。
- `libbpf/`：`SEC()`、`__uint/__type/__array` 等 map 定义宏，`bpf_core_read` 与 `bpf_core_field_exists` 的 CO-RE 重定位写法，`PT_REGS_PARM*` 寄存器访问宏，以及 `bpf_object__open`、`bpf_program__attach_kprobe`、`bpf_link__destroy` 等用户态 API 声明。
- `bcc/`：`execsnoop` 与 `opensnoop` 的 libbpf-tools 版（tracepoint 挂载、perf/ring 输出）与 BCC Python 版（kprobe 写法），用作防守侧运行时监控的参照。
- `cilium-ebpf/`：Go 语言的加载库：`MapSpec`/`ProgramSpec`、`link.Kprobe`/`Kretprobe`/`Tracepoint`/`AttachCgroup`/`AttachXDP`/`AttachSocketFilter`、`ringbuf.Reader`、`info.go` 的 `MapInfo` 等对象信息查询。
- `tetragon/`：运行时安全观测的通用 hook 装载方式：`kprobe.multi` 与 `lsm` 的 tail-call 程序数组、`raw_tracepoint/sys_execve` 事件入口、参数读取与过滤的公共代码。
- `falco-rules/`：Falco 的默认规则集，用作“规则面向哪些 syscall/字段”的对照；该文件中没有 bpf 专属规则，仅有 `ptrace`、内核模块装载、`memfd_create` 等相邻规则。
- `bad-bpf/`：`pidhide`（用 `bpf_probe_write_user` 改写 `getdents64` 返回的目录项以隐藏 `/proc/<pid>`）、`sudoadd`、`exechijack`、`textreplace`、`writeblocker`，展示用户态可见性被篡改的具体实现。
- `nysm/`：隐藏 eBPF 程序/映射/链接 ID、auditd 日志、PID 与 socket 的四组程序，展示“eBPF 自身可见性”被对抗的方式。
- `triplecross/`：XDP 触发器与“phantom shell”入口、`getdents64` 隐藏、`execve` 劫持与系统调用注入辅助代码。

未收录的内容：完整仓库历史与 `.git`、二进制文件、构建产物、示例数据、与本专题无直接关系的文件。Linux 仓库包含大量未选文件；上游项目的许可全文均保留。

## 3. 许可原文与使用边界

- `linux/COPYING`、`linux/LICENSES/preferred/GPL-2.0`、`linux/LICENSES/exceptions/Linux-syscall-note`：内核总体许可、GPL-2.0 全文与 syscall note。使用时应逐文件保留 SPDX 与版权头。
- `libbpf/LICENSE` 是 30 字节的双许可声明文本，`libbpf/LICENSE.BSD-2-Clause` 为 BSD-2-Clause 全文；归档按 `BSD-2-Clause` 选项理解，LGPL-2.1 全文未随仓库分发。
- `bcc/LICENSE.txt`、`tetragon/LICENSE`、`falco-rules/LICENSE`、`nysm/LICENSE` 为 Apache-2.0 全文；`cilium-ebpf/LICENSE` 为 MIT；`bad-bpf/LICENSE` 为 BSD-3-Clause；`triplecross/LICENSE` 为 GPL-3.0 全文。上游原文只作静态阅读与拆解依据，本库不修改原文，也不将其并入其它许可代码。
- 所有归档文件均为文本，无真实凭据、个人数据或运行载荷；原文中的示例代码和命令未在本机执行。

## 4. 校验

文件摘要清单为 `SHA256SUMS.txt`，条目路径相对本目录，格式为 `<64 位十六进制>  <相对路径>`。该清单对 9 个来源目录下保存的全部原文共 82 个文件生成；不包含本说明 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身。生成后在 `上游原文/` 目录执行：

```text
sha256sum -c SHA256SUMS.txt
```

全部条目应显示 `OK`（本机无 `sha256sum` 时可用 Python `hashlib.sha256` 按同样清单复验）。归纳清单的生成日期同为 2026-12-20。

## 5. 引用方式

正文行号对应固定提交下的归档文件，例如 `include/uapi/linux/bpf.h:922-960` 指本目录 `linux/include/uapi/linux/bpf.h` 的第 922 至 960 行，而不是上游当前 `HEAD` 的行号（专题正文中引用时带 `linux/` 前缀，如 `linux/include/uapi/linux/bpf.h:922`）。原文与中文补写分文件保存；新增结论、验证设计和版本差异说明写在专题文档中。

<!-- kb-navigation:start -->

- [bad-bpf/](bad-bpf/README.md)
- [bcc/](bcc/)
- [cilium-ebpf/](cilium-ebpf/)
- [falco-rules/](falco-rules/README.md)
- [libbpf/](libbpf/)
- [linux/](linux/)
- [nysm/](nysm/README.md)
- [tetragon/](tetragon/)
- [triplecross/](triplecross/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
