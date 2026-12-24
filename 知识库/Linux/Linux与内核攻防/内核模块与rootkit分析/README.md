# 内核模块与 rootkit 分析

本专题聚焦 Linux 内核模块（LKM）的加载机制与 LKM rootkit 的常见篡改/隐藏手法：以 Linux v6.12 的 `kernel/module/` 源码为“内核侧事实”，以 Diamorphine、ftrace-hook、LiME、kmod 四个固定提交的开源实现为“用户侧样例”，逐段注释并映射到可观测的检测点。**全部内容为静态阅读，未编译、未加载、未在任何内核上执行。**

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 模块加载全链路（`init_module`/`finit_module`/`module_init`/签名与 taint）、`/proc/modules` 与 `/sys/module` 的读取面、系统调用表与 `x64_sys_call` 分发器改写、kprobe/ftrace 挂钩、隐藏模块/进程/文件/端口手法、检测方法与盲区 |
| [检测映射.md](检测映射.md) | 观测层次总表、关键观测点与判据、Sigma/YARA/Suricata 规则方向、盲区表、静态验证方法、库内检测目录链接 |
| [拆解注释/README.md](拆解注释/README.md) | 4 篇分段注释的总表与阅读顺序 |
| [拆解注释/diamorphine-系统调用表与隐藏机制.md](拆解注释/diamorphine-系统调用表与隐藏机制.md) | `diamorphine.c` 逐段注释：符号解析、系统调用表/分发器改写、CR0.WP、getdents 过滤、kill 后门、摘链隐藏 |
| [拆解注释/ftrace-hook-ftrace挂钩与防递归.md](拆解注释/ftrace-hook-ftrace挂钩与防递归.md) | `ftrace_hook.c` 逐段注释：kprobe 取符号、`IPMODIFY` 改 `%rip`、返回地址防递归、`__x64_sys_*` 挂钩 |
| [拆解注释/lime-内存取证模块与内存导出.md](拆解注释/lime-内存取证模块与内存导出.md) | `LiME/src/main.c` 逐段注释：`module_param`、`iomem_resource` 遍历、逐页读物理内存、TCP/磁盘导出 |
| [拆解注释/kmod-insmod与lsmod的用户态路径.md](拆解注释/kmod-insmod与lsmod的用户态路径.md) | `kmod` 的 `insmod`/`lsmod` 源码：`finit_module` 优先、`-f` 标志、`lsmod` 读 `/proc/modules`、卸载路径 |
| [上游原文/README.md](上游原文/README.md) | 5 个上游仓库的 URL、固定 commit、许可、选取范围与文件清单 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 上游文件 SHA-256 清单（相对 `上游原文/` 的路径） |

## 建议阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 1–2 节：先理解内核模块加载链路与 `/proc/modules`、`/sys/module`、kallsyms 三个读取面。
2. [拆解注释/kmod-insmod与lsmod的用户态路径.md](拆解注释/kmod-insmod与lsmod的用户态路径.md)：看用户态到底调了哪个系统调用、`lsmod` 的清单来自哪里。
3. [拆解注释/diamorphine-系统调用表与隐藏机制.md](拆解注释/diamorphine-系统调用表与隐藏机制.md)：系统调用表/分发器改写与隐藏手法。
4. [拆解注释/ftrace-hook-ftrace挂钩与防递归.md](拆解注释/ftrace-hook-ftrace挂钩与防递归.md)：不碰系统调用表的另一条挂钩路线。
5. [拆解注释/lime-内存取证模块与内存导出.md](拆解注释/lime-内存取证模块与内存导出.md)：合法 LKM 的全内存读能力，与内存层检测对照。
6. [检测映射.md](检测映射.md)：观测层次、判据、规则方向与盲区。

## 证据状态

| 类别 | 状态 |
| --- | --- |
| 静态来源 | Linux v6.12、Diamorphine、LiME、ftrace-hook、kmod 的固定提交源码与文档，已归档到 `上游原文/` 并以 `SHA256SUMS.txt` 校验 |
| 源码分析 | 本文与 `拆解注释/` 中的行号均对照归档源码；标“推演/未归档”的段落已单独注明，不是源码事实 |
| 本机实测 | **无**。未编译模块、未加载模块、未在内核上执行任何样例；规则未验证命中率 |
| 测试断言 | 无 |

## 来源与许可摘要

| 上游 | 固定提交 | 许可 | 取得日期 | 归档范围 |
| --- | --- | --- | --- | --- |
| Linux（torvalds/linux） | `adc218676eef25575469234709c2d87185ca223a`（v6.12） | GPL-2.0（COPYING、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note`） | 2026-12-20 | `Documentation/admin-guide/{tainted-kernels,module-signing}.rst`、`Documentation/trace/{kprobes,kprobetrace,ftrace-uses}.rst`、`kernel/module/{main,procfs,sysfs,signing,kallsyms,tracking}.c`、`kernel/module/internal.h`、`include/linux/{module,list,kprobes,ftrace,kallsyms,proc_fs,seq_file}.h`、`include/uapi/linux/module.h`、`kernel/{kprobes.c,kallsyms.c,params.c}`、`kernel/trace/ftrace.c`、`fs/proc/{generic,base,inode,root}.c` 等 31 个文件 |
| Diamorphine（m0nad） | `7f0aaf1a60797558330b2a30f45017a255da38ef` | BSD-3-Clause（`LICENSE.txt`）；源码 `MODULE_LICENSE("Dual BSD/GPL")` | 2026-12-20 | `diamorphine.c`、`diamorphine.h`、`Makefile`、`README.md`、`LICENSE.txt` |
| LiME（504ensicsLabs/LiME） | `7511bffe797df9d87ae4db853ef123745cc5bc2c` | GPL-2.0-only（`LICENSE`、源文件 SPDX） | 2026-12-20 | `src/{main.c,lime.h,disk.c,tcp.c}`、`README.md`、`LICENSE` |
| ftrace-hook（ilammy/ftrace-hook） | `ff7bad4cd3de3d5ed8fe2baf8a1676d1cec7b5d8` | GPL-2.0（`LICENSE`）；`MODULE_LICENSE("GPL")` | 2026-12-20 | `ftrace_hook.c`、`LICENSE`、`Makefile`、`README.rst` |
| kmod（kmod-project/kmod） | `dfdaf669bf2c432527911341db17dac68c9c2dca` | LGPL-2.1（`COPYING`）；`tools/*.c` 为 GPL-2.0-or-later | 2026-12-20 | `man/{kmod,insmod,rmmod,lsmod,modinfo,modprobe}.8.scd`、`man/modprobe.d.5.scd`、`libkmod/libkmod-module.c`、`tools/{insmod,lsmod}.c` |

- 详细来源登记（含未复制来源）：[知识库/参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md](../../../参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md)。
- 跳过未复制的上游：`sysprog21/lkmpg`（`5854698bc4535357d9c40d4eefa5241ef3bd814e`，OSL-3.0，与 GPL 不兼容，只在来源说明登记）；`kmod/man/modprobe.d.5.scd` 在 [Linux持久化全景/上游原文/kmod](../../../检测响应/持久化与启动链/Linux持久化全景/上游原文/kmod/man/modprobe.d.5.scd) 已有归档，本专题不重复复制（`上游原文/README.md` 有说明）。

## 使用边界

- 上游样例（Diamorphine、ftrace-hook）是攻击性 rootkit 的教学实现，仅供在隔离实验环境理解机理；本专题不提供可直接使用的加载/部署步骤。LiME 是合法取证工具。
- 文中“推演/未归档”的段落不是源码事实，复现前须实测（见 [检测映射.md](检测映射.md) 第 5 节）。
- 许可遵循各上游：GPL/LGPL/BSD 原文与 LICENSE 均随 `上游原文/` 保留。

## 相邻目录

- [Linux进程注入与内存执行](../Linux进程注入与内存执行/README.md)
- [Linux 方向总目录](../../README.md)（原标签“红队与对抗总览”有误，该路径实际指向 `知识库/Linux/README.md`，R-AUDIT-64 更正）；本专题所属目录：[Linux与内核攻防](../README.md)
- [检测响应总览](../../../检测响应/README.md)
- [Linux持久化全景（kmod man 归档）](../../../检测响应/持久化与启动链/Linux持久化全景/README.md)
- [来源说明：内核模块与rootkit分析](../../../参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md)

## 出处

- 固定提交：Linux `adc218676eef25575469234709c2d87185ca223a`、Diamorphine `7f0aaf1a60797558330b2a30f45017a255da38ef`、LiME `7511bffe797df9d87ae4db853ef123745cc5bc2c`、ftrace-hook `ff7bad4cd3de3d5ed8fe2baf8a1676d1cec7b5d8`、kmod `dfdaf669bf2c432527911341db17dac68c9c2dca`。
- 取得日期：2026-12-20（上游原文）；来源说明 2026-12-21。
- 许可：见上表与 `上游原文/` 各仓库的 `LICENSE`/`COPYING`。
- 适用条件：源码行号对应上述提交；行为描述以 Linux 6.12 为准，其它版本行号与行为可能有差异。未编译、未加载、未执行。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
