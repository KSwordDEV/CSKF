# 来源说明：内核模块与 rootkit 分析

本页登记 `知识库/红队与对抗/Linux与内核攻防/内核模块与rootkit分析/` 专题的上游来源、固定提交、许可与校验方式。取得日期：上游原文 **2026-12-20**；本来源说明 **2026-12-21**。

## 一、已归档来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| [linux](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git) | torvalds | `adc218676eef25575469234709c2d87185ca223a`（v6.12） | GPL-2.0（`COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note`） | [知识库/红队与对抗/Linux与内核攻防/内核模块与rootkit分析/上游原文/linux](../../../../知识库/红队与对抗/Linux与内核攻防/内核模块与rootkit分析/上游原文/linux) | `Documentation/admin-guide/{tainted-kernels,module-signing}.rst`、`Documentation/trace/{kprobes,kprobetrace,ftrace-uses}.rst`、`kernel/module/{main,procfs,sysfs,signing,kallsyms,tracking}.c`、`kernel/module/internal.h`、`include/linux/{module,list,kprobes,ftrace,kallsyms,proc_fs,seq_file}.h`、`include/uapi/linux/module.h`、`kernel/{kprobes.c,kallsyms.c,params.c}`、`kernel/trace/ftrace.c`、`fs/proc/{generic,base,inode,root}.c`、`COPYING`、`LICENSES/...`（31 个文件） |
| Diamorphine | m0nad | `7f0aaf1a60797558330b2a30f45017a255da38ef` | BSD-3-Clause（`LICENSE.txt`）；`diamorphine.c:709` `MODULE_LICENSE("Dual BSD/GPL")` | [上游原文/Diamorphine](../../../../知识库/红队与对抗/Linux与内核攻防/内核模块与rootkit分析/上游原文/Diamorphine) | `diamorphine.c`、`diamorphine.h`、`Makefile`、`README.md`、`LICENSE.txt`（5 个文件） |
| LiME | 504ensicsLabs | `7511bffe797df9d87ae4db853ef123745cc5bc2c` | GPL-2.0-only（`LICENSE` 为 GPLv2 全文；源文件 `SPDX-License-Identifier: GPL-2.0-only`，`src/main.c:9`） | [上游原文/LiME](../../../../知识库/红队与对抗/Linux与内核攻防/内核模块与rootkit分析/上游原文/LiME) | `src/{main.c,lime.h,disk.c,tcp.c}`、`README.md`、`LICENSE`（6 个文件） |
| ftrace-hook | ilammy | `ff7bad4cd3de3d5ed8fe2baf8a1676d1cec7b5d8` | GPL-2.0（`LICENSE`）；`ftrace_hook.c:21` `MODULE_LICENSE("GPL")` | [上游原文/ftrace-hook](../../../../知识库/红队与对抗/Linux与内核攻防/内核模块与rootkit分析/上游原文/ftrace-hook) | `ftrace_hook.c`、`LICENSE`、`Makefile`、`README.rst`（4 个文件） |
| kmod | kmod-project | `dfdaf669bf2c432527911341db17dac68c9c2dca` | LGPL-2.1（`COPYING`）；`tools/*.c` 与 `libkmod/libkmod-module.c` 头部 `SPDX-License-Identifier: GPL-2.0-or-later`（`tools/insmod.c:1`、`tools/lsmod.c:1`） | [上游原文/kmod](../../../../知识库/红队与对抗/Linux与内核攻防/内核模块与rootkit分析/上游原文/kmod) | `man/{kmod,insmod,rmmod,lsmod,modinfo,modprobe}.8.scd`、`man/modprobe.d.5.scd`、`libkmod/libkmod-module.c`、`tools/{insmod,lsmod}.c`、`COPYING`（11 个文件） |

`modprobe.d.5.scd` 说明：该文件在 [Linux持久化全景/上游原文/kmod](../../../../知识库/红队与对抗/持久化与启动链/Linux持久化全景/上游原文/kmod/man/modprobe.d.5.scd) 已有同版本归档；本专题保留了一份以便 `上游原文/kmod` 自洽，正文的“不重复复制”说明与该校验并存。以 `上游原文/SHA256SUMS.txt` 为准。

## 二、仅登记未复制

| 上游 | 发布者 | 固定提交 | 许可 | 未复制原因 |
| --- | --- | --- | --- | --- |
| [lkmpg](https://github.com/sysprog21/lkmpg)（Linux Kernel Module Programming Guide） | sysprog21 | `5854698bc4535357d9c40d4eefa5241ef3bd814e` | OSL-3.0（`LICENSE`） | 许可为 OSL-3.0，非 GPL 兼容，与内核模块示例的使用场景不匹配；且本专题仅需其概念性内容，未复制任何文件 |

其他在正文中被提及但未归档的内核源文件（以 `上游原文/linux` 的同一提交为参照，未复制）：`scripts/sign-file`、`tools/debugging/kernel-chktaint`、`include/linux/poison.h`、`arch/x86` 中 `x64_sys_call` 的生成代码、`include/linux/sched.h`。正文引用它们时只作文字说明，不给行号。

## 三、取得方式与校验

- 取得方式：`git clone --depth 1 --filter=blob:none --sparse` 后 `git sparse-checkout set` 指定路径，经本地代理 `http://127.0.0.1:17897` 拉取；每个仓库检出到 `work/redteam/g3-lkm-rootkit/tmp/<repo>`，复制所需文件到 `上游原文/<repo>/`（保留 `LICENSE`/`COPYING` 与 `LICENSES/`）。
- 校验：`上游原文/SHA256SUMS.txt` 共 **57** 条（相对 `上游原文/` 的路径，sha256 小写十六进制 + 两个空格 + 路径），用 `sha256sum -c SHA256SUMS.txt` 复验 **57/57 通过，0 不一致**（`上游原文/README.md` 与 `SHA256SUMS.txt` 自身不在清单内）。
- 体量：`上游原文/` 下 57 个上游文件合计约 **1,067,701 字节**（linux 860,550；Diamorphine 23,252；LiME 42,213；ftrace-hook 29,898；kmod 111,788）。
- 临时克隆目录 `work/redteam/g3-lkm-rootkit/tmp/` 在交付前删除。

## 四、未执行声明

本专题全部内容为**静态阅读**：未编译任何模块或工具，未 `insmod`/`finit_module` 加载任何模块，未在真实内核上执行任何样例，未运行任何检测规则或验证规则命中率。文中标“推演/未归档”的段落不是源码事实。

## 五、已知缺口

1. `sysprog21/lkmpg` 因 OSL-3.0 许可未归档，只登记；其示例仅作概念参考。
2. 端口隐藏（`/proc/net/tcp` 过滤、`seq_file` 层 hook）没有归档对应实现，正文相关段落明确标注为“未归档推演”。`procfs` 读写 hook、VFS hook 两类手法同样只有机理说明，无本专题源码。
3. `register_kprobe` 的 `EXPORT_SYMBOL` 行号、`find_module` 的查找路径（是否只遍历 `modules` 链表）未逐行核验，正文已标注。
4. `/proc/<pid>/stat` 的 `flags` 字段是否直接导出 `task->flags`（用于查 `PF_INVISIBLE=0x01000000`）为推演，需实测确认。
5. 规则（Sigma/YARA/Suricata 方向）未用工具做语法校验，也未做样本命中验证。
6. `arch/x86` 的 `x64_sys_call` 生成代码未归档，`flipswitch_func` 的适用范围（具体内核版本/配置）只按 Diamorphine 源码注释与 `LINUX_VERSION_CODE` 条件推断。
7. kmod 中 `modprobe.d.5.scd` 与 [Linux持久化全景](../../../../知识库/红队与对抗/持久化与启动链/Linux持久化全景/上游原文/kmod) 的归档重复，未做去重处理（两份内容一致，提交相同）。
