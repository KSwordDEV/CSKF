# 漏洞利用基础

本专题面向“内存破坏类漏洞如何被触发、如何被利用、缓解机制改变哪一步、调试时看什么”的基础问题。专题归档公开教学仓库 how2heap 的 glibc 堆利用示例、pwntools 的 ROP/GDB 文档与源码、Microsoft Win32 文档中的 DEP/CFG/PE 元数据与缓冲区溢出说明，以及 Linux 内核的自我保护、CET 影子栈与虚拟地址布局文档；在此基础上补写中文导读、逐行拆解与记录模板。

范围只含公开教学材料和官方文档。专题不收录任何他人靶场 flag、真实目标信息或针对真实目标的测试记录；示例代码与建议实验均针对自建本地程序。

## 目录

| 路径 | 内容 |
| --- | --- |
| [README.md](README.md) | 本文件：范围、阅读顺序、证据状态、来源许可 |
| [内存破坏与常见漏洞类型.md](内存破坏与常见漏洞类型.md) | 栈/堆溢出、空字节溢出、UAF、double free、整数溢出、未初始化内存、间接调用目标被控等类型与对应依据 |
| [缓解机制-Windows与Linux.md](缓解机制-Windows与Linux.md) | DEP、CFG、PE 元数据、Linux 内核 RWX/canary/KASLR、CET 影子栈与 IBT、x86-64 地址布局 |
| [栈溢出与ROP.md](栈溢出与ROP.md) | 栈帧、返回地址定位、pwntools cyclic/ELF/ROP、GDB 调试循环、SROP 与 ret2dlresolve 的文档入口 |
| [堆利用基础.md](堆利用基础.md) | glibc chunk 布局、tcache/fastbin/unsorted 机制、how2heap 示例导读、tcache poisoning 与 unsafe unlink 完整拆解 |
| [调试与实验记录.md](调试与实验记录.md) | 静态与运行证据、how2heap/pwntools 的公开调试流程、空白记录模板、自建靶场实验清单 |
| [拆解注释/tcache-poisoning-2.31与2.35对照注释.md](拆解注释/tcache-poisoning-2.31与2.35对照注释.md) | 两个版本示例的逐行对照：tcache next、safe-linking、对齐要求 |
| [拆解注释/unsafe-unlink-2.35注释.md](拆解注释/unsafe-unlink-2.35注释.md) | `unsafe_unlink.c` 的 fake chunk 布置、unlink 校验、写原语与栈写回 |
| [拆解注释/pwntools-ROP与GDB注释.md](拆解注释/pwntools-ROP与GDB注释.md) | `rop.py`、`gdb.py` 文档字符串的要点与对应行号 |
| [检测映射.md](检测映射.md) | 本地漏洞利用教学的进程/崩溃/缓解观测面、Sigma/YARA/Suricata 方向与隔离验证矩阵（全部未运行） |
| [上游原文/README.md](上游原文/README.md) | 四个来源的地址、固定提交、许可、选取与排除 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 36 个上游文件的 SHA-256 清单（路径相对 `上游原文/`） |

## 建议阅读顺序

1. 先读 [内存破坏与常见漏洞类型.md](内存破坏与常见漏洞类型.md)，把“输入越界”与“获得什么原语”分开。
2. 读 [缓解机制-Windows与Linux.md](缓解机制-Windows与Linux.md)，确认 canary、NX/DEP、ASLR、CFG、CET 分别阻断哪一步。
3. 读 [栈溢出与ROP.md](栈溢出与ROP.md) 与 [pwntools ROP/GDB 注释](拆解注释/pwntools-ROP与GDB注释.md)，对照 `上游原文/pwntools/pwnlib/rop/rop.py`、`pwnlib/gdb.py` 与 `docs/source/intro.rst`。
4. 读 [堆利用基础.md](堆利用基础.md)，再按 [tcache 对照注释](拆解注释/tcache-poisoning-2.31与2.35对照注释.md)、[unsafe unlink 注释](拆解注释/unsafe-unlink-2.35注释.md) 对照 how2heap 源码。
5. 最后读 [调试与实验记录.md](调试与实验记录.md)，在自己的隔离环境中选择实验并填写记录模板。

## 证据状态

- 专题内容来自对固定提交上游文件的**静态阅读与推导**；未编译、未运行任何 how2heap 示例、pwntools 代码或自建靶场程序。
- 文中“来源原文”指可直接在上游文件中读到的语句，均给出文件与行号；“机制说明/预期”是按通用编译与分配器知识补充的解释，已在各节标注。
- 校验：在 `上游原文/` 执行 `sha256sum -c SHA256SUMS.txt`，36 个文件全部 `OK`（2026-12-21）。清单不含归档索引 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身；上游项目自带的 `how2heap/README.md` 作为逐字原文计入清单。36 个上游文件合计 313,766 字节，最大文件为 `pwntools/pwnlib/rop/rop.py`（66,816 字节），全部小于 5 MB。

## 来源与许可摘要

| 来源 | 固定版本 | 许可 | 归档内容 |
| --- | --- | --- | --- |
| [shellphish/how2heap](https://github.com/shellphish/how2heap) | `0205b88e1da730f582de259f59638b10da4956e7` | MIT（`how2heap/LICENSE`） | 14 个文件：12 个 C 示例、LICENSE 与上游 README，含基础分配器示例、tcache poisoning 两版本、unsafe unlink、fastbin dup、null byte 等 |
| [Gallopsled/pwntools](https://github.com/Gallopsled/pwntools) | `c14d7326c1b45b14f660491cd315f08dbae9cc5e` | 主要为 MIT，少数 GPL/BSD（`pwntools/LICENSE-pwntools.txt`）；例外目录未选 | `docs/source/` 7 篇文档、`pwnlib/rop/rop.py`、`pwnlib/gdb.py` |
| [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0（`microsoft-win32/LICENSE`）；代码 MIT（`LICENSE-CODE`） | CFG、PE 元数据、缓冲区溢出、DEP 四篇 |
| [torvalds/linux](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git) | `1e61db4fe7c354e8414e0ea90424301678ab0d41` | GPL-2.0 WITH Linux-syscall-note（`linux/COPYING`）及许可原文 | 内核自我保护、CET 影子栈、x86-64 内存布局三篇 |

取得日期均为 2026-12-21。许可原文、逐文件路径与排除范围见 [上游原文/README.md](上游原文/README.md)；完整来源说明见 [漏洞利用基础来源说明](../../../参考资料/来源说明/红队与对抗/漏洞利用基础.md)。

## 出处与许可

原创正文与拆解注释采用项目 MIT 许可；上游原文、引用片段与许可文件按各自原许可归属，保留版权与许可文本。上游固定提交与校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [内存破坏与常见漏洞类型.md](内存破坏与常见漏洞类型.md)
- [堆利用基础.md](堆利用基础.md)
- [栈溢出与ROP.md](栈溢出与ROP.md)
- [检测映射.md](检测映射.md)
- [缓解机制-Windows与Linux.md](缓解机制-Windows与Linux.md)
- [调试与实验记录.md](调试与实验记录.md)

<!-- kb-navigation:end -->
