# Linux 进程注入与内存执行：来源说明

本说明对应专题 [Linux 进程注入与内存执行](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/README.md)。归档日期统一记为 **2026-12-20**。保存内容全部是公开文本原文、许可文本和本库补写说明，未保存真实凭据或个人数据；这是静态资料归档，未编译或运行上游项目、示例、测试和检测规则。

## 1. 来源清单

| 发布者 | 仓库 / URL | 固定提交 | 许可依据 |
| --- | --- | --- | --- |
| Linux kernel project（Linus Torvalds 维护） | <https://github.com/torvalds/linux> | `adc218676eef25575469234709c2d87185ca223a`（v6.12） | 仓库 `COPYING` 声明 GPL-2.0 WITH Linux-syscall-note；归档的 `kernel/ptrace.c`、`fs/exec.c`、`fs/binfmt_elf.c` 头标 SPDX `GPL-2.0-only`，`fs/proc/base.c` 头标 `GPL-2.0`，`include/uapi/linux/{ptrace,memfd}.h` 头标 `GPL-2.0 WITH Linux-syscall-note`；随附 `COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note` |
| Linux man-pages project 维护者 | <https://github.com/mkerrisk/man-pages> | `dafe817dae080f1b69f427ede6f396190a365fcf` | 逐页文件头：`ptrace.2`、`memfd_create.2` 为 `GPL-2.0-or-later`；`proc_pid_mem.5` 为 `GPL-3.0-or-later`；`process_vm_readv.2` 为 `Linux-man-pages-copyleft`；`ld.so.8` 为 `PUBLIC_DOMAIN`；随附 GPL-2.0-or-later、GPL-3.0-or-later、Linux-man-pages-copyleft 三份全文 |
| Artemis21（Miriam Vellacott） | <https://github.com/Artemis21/ptrace-inject> | `e11f1bfd2e6114cb71ecd8fcbde2be2f10212f85` | MIT License，随附 `LICENSE` |
| Anvil Secure | <https://github.com/anvilsecure/ulexecve> | `495f825426478b93ddb337ac0c2ae45de23e1f20` | BSD-3-Clause，随附 `LICENSE`；脚本版本声明 1.5 |
| czee / The xtap developers | <https://github.com/czee/xtap> | `028f636b9a46ecdd47d3fa32501ea3f82cacf3de` | `Cargo.toml` 声明 `MIT OR Apache-2.0 OR Apache-2.0 WITH LLVM-exception`；本库选择 MIT，随附 `LICENSE-MIT` |

归档后以 `git ls-remote <repo> HEAD` 复核：ptrace-inject、ulexecve、xTap 当前 `HEAD` 与固定提交一致；Linux 当前 `HEAD` 为 `1e61db4fe7c354e8414e0ea90424301678ab0d41`，man-pages 当前 `HEAD` 为 `ae6b221882ce71ba82fcdbe02419a225111502f0`，两者已前进。文中的提交、行号和固定引用一律按上表，不随当前 `HEAD` 改写。

## 2. 取得方式与选定范围

从上述 GitHub 仓库取得固定提交中的文本文件，按目录 [上游原文](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/README.md) 保存；逐文件 SHA-256 见其 `SHA256SUMS.txt`。没有对上游运行脚本、构建、测试或应用补丁。

- **Linux 内核**：选取 `kernel/ptrace.c`、`fs/proc/base.c`、`mm/memfd.c`、`fs/exec.c`、`fs/binfmt_elf.c` 与 `include/uapi/linux/{ptrace,memfd}.h`。用于核对 ptrace 请求分发、权限检查、`/proc/<pid>/mem` 读写、memfd 创建与执行封存、exec 主链及 ELF 装载入口。排除完整仓库、其他体系结构、文档、测试和未引用的内核子系统。
- **man-pages**：选取 `ptrace(2)`、`memfd_create(2)`、`process_vm_readv(2)`、`proc_pid_mem(5)`、`ld.so(8)` 五页。用于确认系统调用语义、错误码、权限模式、memfd 标志与动态链接器行为；排除其他手册页与生成的中文译文。
- **ptrace-inject**：保存 `Cargo.toml`、`README.md`、`LICENSE` 和 `src/` 五个 Rust 文件。用于逐行拆解远程写入、寄存器设置和调用恢复流程；Cargo 依赖缓存、锁文件、构建产物与未选资产排除。
- **ulexecve**：保存 `ulexecve.py`、`README.md`、`LICENSE`。用于拆解用户态 ELF 解析、地址空间映射、auxv 修补与跳转代码生成；单文件项目之外的文件、运行产物和测试数据排除。
- **xTap**：保存 `Cargo.toml`、`README.md`、`LICENSE-MIT`，以及 `src/lib.rs`、`src/externs.rs`、`src/env.rs`、`src/log.rs`、`src/net.rs`、`src/hooks/{mod,hook,bind,connect}.rs`。用于分析 `LD_PRELOAD` 导出符号覆盖、`dlsym(RTLD_NEXT)` 和线程局部递归保护；不保存 Cargo 构建缓存、其他平台代码或二进制。

## 3. 许可与分发边界

所有归档原文保留原有版权声明与许可文件，本库未改写上游文本。GPL 系列内核源码与手册页按各自文件头及随附许可使用，注明来源、固定提交与改动边界；GPL-3.0-or-later 的 `proc_pid_mem.5` 与 GPL-2.0 系文件分别保留对应全文。MIT、BSD-3-Clause 与 PUBLIC_DOMAIN 页面按各自声明保存。知识库新增的中文说明和整理结构按项目约定采用 MIT。

`xtap/` 的多许可声明允许在 MIT 选项下使用；若后续再分发其修改版，需保留版权与许可声明，并按所选 MIT 条款处理。原文中的脱敏占位符不用于还原真实联系方式。

## 4. 校验清单

目标目录 [上游原文/SHA256SUMS.txt](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/SHA256SUMS.txt) 共 41 条，逐项覆盖：

- Linux：10 个文件（7 个源码/头文件 + 3 个许可/例外文本）；
- man-pages：8 个文件（5 篇手册页 + 3 份许可文本）；
- ptrace-inject：8 个文件；
- ulexecve：3 个文件；
- xTap：12 个文件。

校验命令（在 `上游原文/` 下执行）：`sha256sum -c SHA256SUMS.txt`。归档时已执行并得到 41 条 `OK`。清单不包含专题派生文档和 `上游原文/README.md`、`SHA256SUMS.txt` 自身；各来源目录内的 `README.md` 属于取得的上游原文，已纳入校验。

## 5. 证据与缺口

- 证据类型：公开手册页与内核/项目源码的静态阅读、行号对照和 SHA-256 校验；机制推导见 [机制与源码拆解](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/机制与源码拆解.md)，观测点与规则方向见 [检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md)。
- 本机实测：无。未在目标主机核对 Yama、`vm.memfd_noexec`、LSM、seccomp 或内核配置，未采集 auditd、eBPF、ETW 或网络日志，`检测映射.md` 中标为“预期推理”的事件字段和规则条件须在隔离环境验证。
- 未归档的内核实现：Yama、完整 LSM 钩子、seccomp、其他 ELF 格式处理与内核审计实现；文中涉及这些模块的断言来自公开机制资料和源码接口推理，部署前需按目标版本补核。
- xTap 的重入、`try_ip` 局部地址生命周期和 connect 预绑定行为是对所选源码的静态推导，未编译、链接或运行验证；`Cargo.lock` 未归档，精确依赖版本需在目标提交自行解析。
- ulexecve 的 x86_64 限制、固定 `AT_PLATFORM` 和未实现的分段权限调整来自所存版本，其他架构与上游改进分支未覆盖。
