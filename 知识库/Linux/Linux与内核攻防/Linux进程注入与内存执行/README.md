# Linux 进程注入与内存执行

本专题讨论 Linux 用户态的五条相邻路径：`ptrace` 修改已运行进程、`/proc/<pid>/mem` 读写地址空间、`memfd_create` + `fexecve` 执行无文件系统路径的 ELF、通过 `LD_PRELOAD` 在动态链接时替换符号，以及不经 `execve` 的纯用户态 ELF 装载器（ulexecve）。重点放在内核权限判定、进程地址空间与执行状态的变化、用户态装载步骤，以及每条路径在审计、跟踪、内存和网络观测中的落点。

内容全部来自公开文档、Linux v6.12 内核源码与公开项目源码的静态阅读和源码文本分析。没有编译或运行 `ulexecve`、`ptrace-inject`、`xtap`，没有向任何进程注入代码、创建 `memfd`、设置 `LD_PRELOAD`、运行检测规则或采集主机事件。核对的是上游文件与 SHA-256，不是运行结果。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：权限与 dumpable 前提，`ptrace` 与 `/proc/pid/mem` 的调用链和版本差异，`memfd` 标志/封存与 `binfmt_elf` 的关系，`LD_PRELOAD` 解析条件和 xTap 重入保护与预绑定路径的静态行为，ulexecve 的 ELF 装载、auxv 修补与跳转代码，失败现象与检测盲区 |
| [拆解注释/ptrace-inject-shellcode调用与恢复.md](拆解注释/ptrace-inject-shellcode调用与恢复.md) | `ptrace-inject` 的 6 字节 shellcode、寄存器布置、`dlopen`/`malloc`/`free` 远程调用、等待 trap 与恢复 |
| [拆解注释/ulexecve-ELF映射与跳转代码.md](拆解注释/ulexecve-ELF映射与跳转代码.md) | ELF 解析与校验、匿名 RWX 映射、PT_LOAD 复制、auxv 修补、寄存器清零、延时系统调用、入口跳转、`memfd` 回退路径 |
| [拆解注释/xtap-符号钩子与重入守护.md](拆解注释/xtap-符号钩子与重入守护.md) | `no_mangle` 符号覆盖、`dlsym(RTLD_NEXT)`、`OnceLock`、线程局部递归保护和 `bind`/`connect` 路径 |
| [检测映射.md](检测映射.md) | 系统观测点表、字段与判据、Sigma/YARA/Suricata 规则方向、覆盖条件与盲区、隔离验证设计；区分来源报告、源码推理与本机实测（本机无实测） |
| [上游原文/README.md](上游原文/README.md) | 各来源地址、固定提交、许可、选取与排除范围、校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 41 个归档上游文件的 SHA-256，按 `上游原文/` 相对路径列出 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Linux进程注入与内存执行.md) | 许可依据、归档边界、取得方式、未执行声明与已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 节，建立共同前提：`PTRACE_MODE_ATTACH_*` 凭证检查、`dumpable`、Yama 限制、`ptrace` 的线程停止状态和内存访问入口。
2. 读第 4～5 节与 [ptrace-inject 注释](拆解注释/ptrace-inject-shellcode调用与恢复.md)，把 `injection.rs` 的寄存器修改和 6 字节覆盖对应到内核 ptrace 内存写入（`PTRACE_POKETEXT/POKEDATA` 转入 `generic_ptrace_pokedata`，`FOLL_FORCE`）与 `PTRACE_SETREGSET`，再对照 `/proc/pid/mem` 的 `FOLL_FORCE` 与持久的 `mm` 引用。
3. 读第 6 节与 [ulexecve 注释](拆解注释/ulexecve-ELF映射与跳转代码.md)，比较“用户态手工装载 ELF”和“`memfd` + `fexecve` 走内核 `execveat`”在内核进程状态上的差别，重点留意 RWX 映射、auxv 和入口地址。
4. 读第 7 节与 [xtap 注释](拆解注释/xtap-符号钩子与重入守护.md)，理解动态链接器的搜索条件、安全执行模式对 `LD_PRELOAD` 的限制，以及仅替换 libc 导出符号的覆盖边界。
5. 最后读 [检测映射.md](检测映射.md)。先看“来源报告/预期推理/本机实测”的标签，再按观测点设计隔离验证；需要核对原文时从 [上游原文/README.md](上游原文/README.md) 进入，按 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验。

## 证据状态

- 静态来源：GNU/Linux man-pages 的 5 篇手册页及其 3 份许可文件、Linux v6.12 的 7 个内核源码/头文件及 3 份许可/例外文件、ulexecve v1.5、ptrace-inject 与 xTap 的选定源码和许可。行号均相对 `上游原文/` 中的固定提交文件。
- 源码分析：机制文与拆解注释中的调用链、结构字段、标志值和代码片段均来自上述文件；xTap 的线程局部递归保护、`try_ip` 局部缓冲区指针与 connect 预绑定返回值处理等判断属于对源码的静态推演，未经过编译、符号解析或运行验证。
- 本机实测：无。未在目标内核核对 `yama/ptrace_scope`、`vm.memfd_noexec`、LSM、seccomp、`CONFIG_*`，未采集 auditd/ETW/eBPF/网络日志，`检测映射.md` 中的字段名、事件号和验证步骤为公开资料与源码推理结果，部署前需在目标环境确认。
- 测试断言：归档项目自带的 `#[cfg(test)]` 测试和 `test.py` 只作为上游文本的一部分保留，没有执行。

## 来源与许可摘要

- GNU/Linux man-pages（提交 `dafe817dae080f1b69f427ede6f396190a365fcf`）：按各页头声明保存并随附全文：`ptrace.2`、`memfd_create.2` 为 GPL-2.0-or-later，`proc_pid_mem.5` 为 GPL-3.0-or-later，`process_vm_readv.2` 为 Linux-man-pages-copyleft，`ld.so.8` 为 PUBLIC_DOMAIN；归档 5 篇页面与 3 份许可文本。取得日期 2026-12-20。
- Linux 内核（v6.12，提交 `adc218676eef25575469234709c2d87185ca223a`）：所存内核文件头标 GPL-2.0-only 或 GPL-2.0，UAPI 头文件为 GPL-2.0 WITH Linux-syscall-note；保留 `COPYING`、`LICENSES/preferred/GPL-2.0` 与 `Linux-syscall-note`；归档 7 个选定源码/头文件及 3 个许可文件，未保存整个内核树。取得日期 2026-12-20。
- ulexecve v1.5（<https://github.com/anvilsecure/ulexecve>，提交 `495f825426478b93ddb337ac0c2ae45de23e1f20`）：BSD-3-Clause，保留 `LICENSE` 与脚本头部声明；归档 `README.md`、`ulexecve.py`。取得日期 2026-12-20。
- ptrace-inject（<https://github.com/Artemis21/ptrace-inject>，提交 `e11f1bfd2e6114cb71ecd8fcbde2be2f10212f85`）：MIT，保留 `LICENSE`；归档 `README.md`、`Cargo.toml` 与 5 个 `src/*.rs`。取得日期 2026-12-20。
- xTap（<https://github.com/czee/xtap>，提交 `028f636b9a46ecdd47d3fa32501ea3f82cacf3de`）：`Cargo.toml` 声明 `MIT OR Apache-2.0 OR Apache-2.0 WITH LLVM-exception`；本次按 MIT 选项保留 `LICENSE-MIT`，归档 `README.md`、`Cargo.toml` 与选定源码。取得日期 2026-12-20。
- 更完整的发布者、选定/排除范围与校验记录见 [上游原文/README.md](上游原文/README.md) 和 [来源说明](../../../参考资料/来源说明/红队与对抗/Linux进程注入与内存执行.md)。本专题补写文字按项目约定采用 MIT；上游原文保持原样，未改动。

## 相邻目录

- 上级导航：[Linux 方向总目录](../../README.md)（原标签“红队与对抗”有误，该路径实际指向 `知识库/Linux/README.md`，R-AUDIT-64 更正）；本专题所属目录：[Linux与内核攻防](../README.md)
- 检测专题：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)、[直接与间接系统调用](../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)（不同操作系统的系统调用直发问题，可对照“绕过 libc 导出函数不等于绕过内核观测”的分层）
- 检测规则与日志入口：[检测响应](../../../检测响应/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
