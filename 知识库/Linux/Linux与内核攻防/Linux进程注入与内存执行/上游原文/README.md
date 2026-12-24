# 上游原文归档说明

本目录保存 Linux 进程注入与内存执行专题静态拆解所依据的公开原文。取得日期均为 **2026-12-20**。各来源按固定提交选取与专题直接相关的源码、手册页、许可文本，不复制构建产物、二进制或 `.git`。原文保持上游内容，不在此改写；中文解释另见专题的 `拆解注释/` 与 `机制与源码拆解.md`。

## 1. 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可（依据） | 选取范围 |
| --- | --- | --- | --- | --- |
| `linux/` | Linux kernel / <https://github.com/torvalds/linux> | `adc218676eef25575469234709c2d87185ca223a` | 仓库 COPYING 声明 GPL-2.0 WITH Linux-syscall-note；所存内核文件头标 GPL-2.0-only 或 GPL-2.0，两个 UAPI 头另带 Linux-syscall-note；随附 COPYING、GPL-2.0 与 syscall note | `kernel/ptrace.c`、`fs/proc/base.c`、`mm/memfd.c`、`fs/exec.c`、`fs/binfmt_elf.c`、`include/uapi/linux/ptrace.h`、`include/uapi/linux/memfd.h` 及 3 个许可文件 |
| `man-pages/` | GNU/Linux man-pages / <https://github.com/mkerrisk/man-pages> | `dafe817dae080f1b69f427ede6f396190a365fcf` | 逐文件声明：`ptrace.2`、`memfd_create.2` 为 GPL-2.0-or-later；`proc_pid_mem.5` 为 GPL-3.0-or-later；`process_vm_readv.2` 为 Linux-man-pages-copyleft；`ld.so.8` 为 PUBLIC_DOMAIN；随附三份许可全文 | `man/man2/ptrace.2`、`man/man2/memfd_create.2`、`man/man2/process_vm_readv.2`、`man/man5/proc_pid_mem.5`、`man/man8/ld.so.8` 及许可文本 |
| `ptrace-inject/` | Artemis21 / <https://github.com/Artemis21/ptrace-inject> | `e11f1bfd2e6114cb71ecd8fcbde2be2f10212f85` | MIT License（`LICENSE`） | 完整 Rust 源文件：`src/lib.rs`、`src/main.rs`、`src/injection.rs`、`src/process.rs`、`src/libc_addresses.rs`；`Cargo.toml`、`README.md` |
| `ulexecve/` | Anvil Secure / <https://github.com/anvilsecure/ulexecve> | `495f825426478b93ddb337ac0c2ae45de23e1f20` | BSD-3-Clause（`LICENSE` 与源码头部署名） | 单文件实现 `ulexecve.py`（版本 1.5）、`README.md`、`LICENSE` |
| `xtap/` | czee / <https://github.com/czee/xtap> | `028f636b9a46ecdd47d3fa32501ea3f82cacf3de` | Cargo.toml 声明 `MIT OR Apache-2.0 OR Apache-2.0 WITH LLVM-exception`；本库按 MIT 选项归档并保留 `LICENSE-MIT` | `src/lib.rs`、`src/externs.rs`、`src/env.rs`、`src/log.rs`、`src/net.rs`、`src/hooks/*.rs`、`Cargo.toml`、`README.md`、`LICENSE-MIT` |

提交均为取得时上游仓库的固定引用；上游 `HEAD` 在之后可能前进，复现时按上表提交而不是按当前 `HEAD`。`git ls-remote` 在归档后复核了项目当前 `HEAD`，其中 ptrace-inject、ulexecve、xTap 与所列提交一致；Linux 与 man-pages 的 `HEAD` 已前进，本目录仍以固定提交为准。

## 2. 目录与文件

- `linux/`：内核 ptrace 权限、`/proc/<pid>/mem` 文件接口、memfd 创建、exec 主链、ELF 装载；主文件集中在权限判断、写入路径、exec 切换与 binfmt 处理，足以逐行核对文中引用。
- `man-pages/`：`ptrace(2)`、`memfd_create(2)`、`process_vm_readv(2)`、`proc_pid_mem(5)`、`ld.so(8)` 原始 roff 页面，用作系统调用语义、权限检查与加载器行为对照。
- `ptrace-inject/`：命令行注入实现，展示 `PTRACE_ATTACH`、寄存器读写、内存写入、函数调用与 shellcode 的完整用户态流程；中文逐段注释见 [ptrace 拆解注释](../拆解注释/ptrace-inject-shellcode调用与恢复.md)。
- `ulexecve/`：用户态解析 ELF、构造栈与 auxv、生成加载/跳转机器码的 Python 实现；中文对照见 [ulexecve 拆解注释](../拆解注释/ulexecve-ELF映射与跳转代码.md)。
- `xtap/`：通过 `LD_PRELOAD` 覆盖 libc `bind`/`connect` 的 Rust 示例实现；中文对照见 [xTap 拆解注释](../拆解注释/xtap-符号钩子与重入守护.md)。

未收录的内容：完整仓库历史与 `.git`、二进制文件、构建产物、测试数据、与本专题无直接关系的内核子系统或项目文件。Linux 仓库包含大量未选文件；man-pages 其余页面未复制；上游项目的 license 全文均保留。

## 3. 许可原文与使用边界

- `linux/COPYING`：Linux 内核总体许可声明；`linux/LICENSES/preferred/GPL-2.0`：GPL-2.0 全文；`linux/LICENSES/exceptions/Linux-syscall-note`：syscall note 全文。内核文件头中有 GPL-2.0-only / GPL-2.0 标记，UAPI 头文件为 GPL-2.0 WITH Linux-syscall-note；使用时应逐文件保留 SPDX 与版权头。
- `man-pages/LICENSES/` 保存 GPL-2.0-or-later、GPL-3.0-or-later、Linux-man-pages-copyleft 三份全文。各页头的 `SPDX-License-Identifier` 或 `PUBLIC_DOMAIN` 标记是具体页面的适用声明；`ld.so.8` 的 PUBLIC_DOMAIN 标记见其文件头。
- `ptrace-inject/LICENSE`：MIT；`ulexecve/LICENSE`：BSD-3-Clause；`xtap/LICENSE-MIT`：MIT。原文只作静态阅读与拆解依据，本库新增中文说明按项目自有文字管理。
- 所有归档文件均为文本，无真实凭据、个人数据或运行载荷；原文中的示例代码和命令未在本机执行。

## 4. 校验

文件摘要清单为 `SHA256SUMS.txt`，条目路径相对本目录。该清单对 `linux/`、`man-pages/`、`ptrace-inject/`、`ulexecve/`、`xtap/` 下保存的原文、各来源自带 README 与许可文件共 41 个文件生成；不包含本说明 `上游原文/README.md`、`SHA256SUMS.txt` 自身或专题中的派生文档。生成后在 `上游原文/` 目录执行：

```text
sha256sum -c SHA256SUMS.txt
```

全部条目应显示 `OK`。若需对单个来源复核，可进入对应子目录按清单中相对路径核对；归纳清单的生成日期同为 2026-12-20。

## 5. 引用方式

正文行号对应固定提交下的归档文件，例如 `kernel/ptrace.c:276-347` 指本目录 `linux/kernel/ptrace.c` 的第 276 至 347 行，而不是上游当前 `HEAD` 的行号。原文与中文补写分文件保存；新增结论、验证设计和版本差异说明写在专题文档中。

<!-- kb-navigation:start -->

- [linux/](linux/)
- [man-pages/](man-pages/)
- [ptrace-inject/](ptrace-inject/README.md)
- [ulexecve/](ulexecve/README.md)
- [xtap/](xtap/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
