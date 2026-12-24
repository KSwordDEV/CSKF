# 上游原文：漏洞利用基础

本目录保存与“栈溢出、ROP、glibc 堆利用、缓冲区溢出与缓解机制”相关的四个公开来源的选定文件。上游原文未改写、未翻译，许可文件原样保留。取得日期 2026-12-21。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件与上游路径 |
| --- | --- | --- | --- | --- |
| `how2heap/` | <https://github.com/shellphish/how2heap> | `0205b88e1da730f582de259f59638b10da4956e7` | MIT（`LICENSE`，Copyright (c) 2020 Shellphish） | `first_fit.c`、`calc_tcache_idx.c`、`malloc_playground.c`（仓库根目录）；`glibc_2.31/tcache_poisoning.c`；`glibc_2.35/` 下的 `tcache_poisoning.c`、`unsafe_unlink.c`、`fastbin_dup.c`、`fastbin_dup_into_stack.c`、`poison_null_byte.c`、`house_of_einherjar.c`、`house_of_water.c`、`decrypt_safe_linking.c`；`LICENSE`；`README.md`（上游项目说明与构建方式） |
| `pwntools/` | <https://github.com/Gallopsled/pwntools> | `c14d7326c1b45b14f660491cd315f08dbae9cc5e` | 主要为 MIT，少数 GPL/BSD 2-clause（`LICENSE-pwntools.txt`，Copyright (c) 2015 Gallopsled et al.）；例外目录 `pwnlib/constants/`、`pwnlib/data/` 不在所选范围内 | `docs/source/intro.rst`、`docs/source/rop.rst`、`docs/source/gdb.rst`、`docs/source/elf.rst`、`docs/source/rop/rop.rst`、`docs/source/rop/srop.rst`、`docs/source/rop/ret2dlresolve.rst`；`pwnlib/rop/rop.py`、`pwnlib/gdb.py`；`LICENSE-pwntools.txt` |
| `microsoft-win32/` | <https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档正文 CC BY 4.0（`LICENSE`，未在本目录重命名）；仓库内代码 MIT（`LICENSE-CODE`，Copyright (c) Microsoft Corporation） | `desktop-src/SecBP/control-flow-guard.md`、`desktop-src/SecBP/pe-metadata.md`、`desktop-src/SecBP/avoiding-buffer-overruns.md`、`desktop-src/Memory/data-execution-prevention.md`；`LICENSE`、`LICENSE-CODE` |
| `linux/` | <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git> | `1e61db4fe7c354e8414e0ea90424301678ab0d41` | 内核整体 GPL-2.0 WITH Linux-syscall-note（`COPYING`）；`GPL-2.0` 与 `Linux-syscall-note` 原文已保留；`shstk.rst` 与 `mm.rst` 文件头为 `SPDX-License-Identifier: GPL-2.0` | `Documentation/security/self-protection.rst`、`Documentation/arch/x86/shstk.rst`、`Documentation/arch/x86/x86_64/mm.rst`；`COPYING`、`LICENSES/preferred/GPL-2.0`（保存为 `GPL-2.0`）、`LICENSES/exceptions/Linux-syscall-note`（保存为 `Linux-syscall-note`） |

说明：

- 上游文件按上游相对路径存放，例如 `how2heap/glibc_2.35/tcache_poisoning.c` 对应上游仓库同名路径；`linux/GPL-2.0` 与 `linux/Linux-syscall-note` 为便于阅读缩短了文件名，来源路径见上表。
- `pwntools/LICENSE-pwntools.txt` 说明其许可覆盖整个项目，例外仅在 `pwnlib/constants/` 与 `pwnlib/data/`；本目录未复制这两个例外目录。`rop.py`、`gdb.py` 文件内无单独的许可头。
- `microsoft-win32/` 的 Markdown 文档按仓库文档许可 CC BY 4.0 保存；未复制 `ThirdPartyNotices`、Logo 或图片。文档内有些相对链接指向未归档的页面，离线时仅作路径提示。
- `linux/Documentation/security/self-protection.rst` 文件头没有 SPDX 行，按仓库根 `COPYING` 的总体声明保存；`Linux-syscall-note` 原文注明其用于标记用户空间 API（uapi）头文件，并不表示这三篇内核文档本身是 uapi 文件。
- 所有文件均为静态归档；未在本库机器上编译或运行任何上游代码。

## 选取与排除（摘要）

- how2heap 选 14 个文件：12 个 C 示例、`LICENSE` 与上游 `README.md`。README 给出技术清单与 Ubuntu libc、构建方式说明；C 示例含基础分配器、两个版本的 tcache poisoning，以及 fastbin 重复分配、poison null byte、house of einherjar、house of water、safe-linking 解密、unsafe unlink。其余版本（glibc 2.23–2.39 的其他示例）、`glibc_ChangeLog.md`、构建脚本、`glibc-all-in-one` 与外部调试服务链接均未复制。
- pwntools 选入门文档、ROP/GDB 的 Sphinx 入口文档与承载实际文档字符串的 `rop.py`、`gdb.py`；其余模块（tubes、shellcraft、ELF 实现、constants、data、测试与脚本）未复制。
- MicrosoftDocs/win32 选四篇与 DEP、CFG、PE 元数据、缓冲区溢出直接相关的文档；`/GS`、ASLR 等文档只在上游正文中作为链接出现，未展开归档。
- Linux 选内核自我保护、x86 CET 影子栈、x86-64 虚拟地址布局三篇文档；未选内核构建、`/GS` 对应用户态 ASLR 文档等。

更完整的许可与缺口说明见 [来源说明](../../../../参考资料/来源说明/红队与对抗/漏洞利用基础.md)。

<!-- kb-navigation:start -->

- [how2heap/](how2heap/README.md)
- [linux/](linux/)
- [microsoft-win32/](microsoft-win32/)
- [pwntools/](pwntools/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
